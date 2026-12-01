"""Private transport for the existing Materializer and A0 reference consumer.

This bounded manual path replays archived references only. It creates no source,
book, ER, worker, scheduler or approval authority. Full inputs and outputs stay
in the existing owner-only Drive folder; Actions receives a typed projection.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import struct
import subprocess
import tempfile
from types import SimpleNamespace
import zipfile
import zlib

from tools import materialize_system_state as materializer
from tools import run_agent_board as board
from tools.twelve_private_capture import OwnerDrive, Refused, decode, digest, encoded, http

REPO = materializer.REPOSITORY
MODE = 'ARCHIVAL_REFERENCE_REPLAY_T2'
MAX_PACK = 16_000_000
MAX_CONTROL = 65_536
MAX_MEMBERS = 1024
PUBLIC_PATH = board.REPO_ROOT / 'outputs/agent_board_public/receipt.json'
SHA256 = re.compile(r'[0-9a-f]{64}')
SHA1 = re.compile(r'[0-9a-f]{40}')
DRIVE_ID = re.compile(r'[A-Za-z0-9_-]{10,100}')
COUNTS = ('index_count', 'input_count', 'issuer_count', 'generation_count',
          'referenced_row_count', 'referenced_period_count', 'expired_input_count')
CLOSED = dict(source_admission=False, formal_a3=False, validated_er=False,
              a5=False, worker_execution=False, fullrun=False,
              target_or_book_mutation=False, historical_pit=False)
SAFE_REASONS = frozenset(('PRIVATE_CONTEXT_EVENT', 'PRIVATE_CONTEXT_HEAD',
    'PRIVATE_CONTEXT_CONTROL', 'PRIVATE_CONTEXT_PACK', 'PRIVATE_CONTEXT_TEMPLATE',
    'PRIVATE_CONTEXT_OBSERVATION', 'PRIVATE_CONTEXT_REPLAY',
    'PRIVATE_CONTEXT_OUTPUT', 'PRIVATE_CONTEXT_READBACK',
    'PRIVATE_CONTEXT_FAILED', 'PRIVATE_TRANSPORT_REFUSED'))


class Blocked(ValueError):
    pass


def need(value, reason):
    if not value:
        raise Blocked(reason)


def utcnow():
    return datetime.now(timezone.utc)


def event_inputs(env, head):
    """Read private dispatch values without Actions' step-env/shell expansion."""
    path = Path(env.get('GITHUB_EVENT_PATH', ''))
    need(path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_CONTROL,
         'PRIVATE_CONTEXT_EVENT')
    event = decode(path.read_bytes())
    inputs = event.get('inputs') if isinstance(event, dict) else None
    need(isinstance(inputs, dict) and inputs.get('private_context_mode') in (True, 'true')
         and env.get('GITHUB_ACTIONS') == 'true'
         and env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch'
         and env.get('GITHUB_REPOSITORY') == REPO
         and env.get('GITHUB_REF') == 'refs/heads/master'
         and env.get('GITHUB_RUN_ATTEMPT') == '1'
         and re.fullmatch(r'[1-9][0-9]*', env.get('GITHUB_RUN_ID', '')) is not None,
         'PRIVATE_CONTEXT_EVENT')
    need(SHA1.fullmatch(head or '') is not None
         and inputs.get('expected_context_head') == head == env.get('GITHUB_SHA'),
         'PRIVATE_CONTEXT_HEAD')
    for name in ('private_root_folder_id', 'context_control_file_id'):
        need(isinstance(inputs.get(name), str) and DRIVE_ID.fullmatch(inputs[name]),
             'PRIVATE_CONTEXT_EVENT')
    need(isinstance(inputs.get('context_control_sha256'), str)
         and SHA256.fullmatch(inputs['context_control_sha256']), 'PRIVATE_CONTEXT_EVENT')
    # A private dispatch cannot accidentally run the legacy artifact transport.
    need(not inputs.get('source_run_id') and not inputs.get('run_url')
         and not any(env.get(k) for k in ('INPUT_CONTEXT_CONTROL_FILE_ID',
             'INPUT_PRIVATE_ROOT_FOLDER_ID', 'INPUT_CONTEXT_CONTROL_SHA256')),
         'PRIVATE_CONTEXT_EVENT')
    return inputs


def github_client(token):
    need(isinstance(token, str) and bool(token), 'PRIVATE_CONTEXT_OBSERVATION')

    def get(path):
        need(re.fullmatch(r'branches/master|actions/runs/[1-9][0-9]*|issues/670|'
                          r'issues/comments/[1-9][0-9]*', path), 'PRIVATE_CONTEXT_OBSERVATION')
        return decode(http('https://api.github.com/repos/' + REPO + '/' + path,
            headers={'Authorization': 'Bearer ' + token,
                     'Accept': 'application/vnd.github+json'}, credentials=(token,)))
    return get


def member_path(value):
    need(isinstance(value, str) and 0 < len(value) <= 512 and '\\' not in value
         and all(ord(c) >= 32 for c in value), 'PRIVATE_CONTEXT_PACK')
    path = PurePosixPath(value)
    need(not path.is_absolute() and path.as_posix() == value
         and not any(p in ('..', '.', '') for p in path.parts)
         and path.parts[0] != '_current', 'PRIVATE_CONTEXT_PACK')
    return value


def control_value(raw, expected_sha):
    need(0 < len(raw) <= MAX_CONTROL and digest(raw) == expected_sha, 'PRIVATE_CONTEXT_CONTROL')
    value = decode(raw)
    keys = {'schema_version', 'purpose', 'analysis_folder_id', 'input_bundle',
            'intake_path', 'historical_run_id', 'handoff_comment_id', 'expected_context_sha256'}
    need(isinstance(value, dict) and set(value) == keys
         and value['schema_version'] == 'agent-board-private-context-v1'
         and value['purpose'] == MODE, 'PRIVATE_CONTEXT_CONTROL')
    need(isinstance(value['analysis_folder_id'], str)
         and DRIVE_ID.fullmatch(value['analysis_folder_id'])
         and isinstance(value['expected_context_sha256'], str)
         and SHA256.fullmatch(value['expected_context_sha256']), 'PRIVATE_CONTEXT_CONTROL')
    for key in ('historical_run_id', 'handoff_comment_id'):
        need(type(value[key]) is int and value[key] > 0, 'PRIVATE_CONTEXT_CONTROL')
    pack = value['input_bundle']
    need(isinstance(pack, dict) and set(pack) == {'file_id', 'sha256', 'bytes', 'manifest_path'}
         and isinstance(pack['file_id'], str) and DRIVE_ID.fullmatch(pack['file_id'])
         and isinstance(pack['sha256'], str) and SHA256.fullmatch(pack['sha256'])
         and type(pack['bytes']) is int and 0 < pack['bytes'] <= MAX_PACK, 'PRIVATE_CONTEXT_CONTROL')
    member_path(pack['manifest_path'])
    member_path(value['intake_path'])
    return value


def bounded_member(raw, archive, name, size):
    """Do not trust ZIP's declared file_size to bound decompressor allocation.

    Only the plain stored/deflated handoff format is accepted. A lying length,
    hidden deflate suffix, local/central disagreement or CRC mismatch is refused
    with at most the reserved output budget plus one byte decompressed.
    """
    info = archive.getinfo(name)
    need(type(size) is int and 0 < size <= MAX_PACK and info.file_size == size
         and 0 <= info.header_offset <= len(raw)-30, 'PRIVATE_CONTEXT_PACK')
    header = struct.unpack_from('<4s5H3I2H', raw, info.header_offset)
    need(header[0] == b'PK\x03\x04' and header[2] in (0, 0x800)
         and header[2] == info.flag_bits and header[3] == info.compress_type
         and header[6:9] == (info.CRC, info.compress_size, info.file_size),
         'PRIVATE_CONTEXT_PACK')
    start = info.header_offset + 30
    data_start = start + header[9] + header[10]
    data_end = data_start + info.compress_size
    need(data_start <= data_end <= len(raw)
         and raw[start:start+header[9]].decode('utf-8' if header[2] & 0x800 else 'cp437') == name,
         'PRIVATE_CONTEXT_PACK')
    compressed = memoryview(raw)[data_start:data_end]
    if info.compress_type == zipfile.ZIP_STORED:
        need(info.compress_size == size, 'PRIVATE_CONTEXT_PACK')
        content = bytes(compressed)
    else:
        need(info.compress_type == zipfile.ZIP_DEFLATED, 'PRIVATE_CONTEXT_PACK')
        decoder = zlib.decompressobj(-zlib.MAX_WBITS)
        content = decoder.decompress(compressed, size+1)
        need(len(content) == size and decoder.eof
             and not decoder.unused_data and not decoder.unconsumed_tail, 'PRIVATE_CONTEXT_PACK')
    need(len(content) == size and zlib.crc32(content) & 0xffffffff == info.CRC,
         'PRIVATE_CONTEXT_PACK')
    return content


def restore_pack(raw, control, root):
    """Use the existing handoff files/hash manifest; never extract arbitrary ZIP paths."""
    pin = control['input_bundle']
    need(len(raw) == pin['bytes'] and digest(raw) == pin['sha256'], 'PRIVATE_CONTEXT_PACK')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        infos = archive.infolist()
        names = [member_path(info.filename) for info in infos]
        need(1 < len(infos) <= MAX_MEMBERS and len(set(names)) == len(names)
             and sum(info.file_size for info in infos) <= MAX_PACK
             and all(not info.is_dir() and not info.flag_bits & 1
                     and stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG)
                     for info in infos), 'PRIVATE_CONTEXT_PACK')
        need(pin['manifest_path'] in names, 'PRIVATE_CONTEXT_PACK')
        manifest_size = archive.getinfo(pin['manifest_path']).file_size
        need(0 < manifest_size <= 1_000_000, 'PRIVATE_CONTEXT_PACK')
        manifest_raw = bounded_member(raw, archive, pin['manifest_path'], manifest_size)
        manifest = decode(manifest_raw)
        need(isinstance(manifest, dict)
             and manifest.get('schema_version') == 'research-handoff-bundle-v1'
             and manifest.get('research_only') is True
             and manifest.get('production_activation_allowed') is False
             and manifest.get('missing_inputs') == []
             and isinstance(manifest.get('files'), list), 'PRIVATE_CONTEXT_PACK')
        members = {}
        remaining = MAX_PACK-manifest_size
        for row in manifest['files']:
            need(isinstance(row, dict) and set(row) == {'path', 'bytes', 'sha256'}, 'PRIVATE_CONTEXT_PACK')
            name = member_path(row['path'])
            need(name not in members and name != pin['manifest_path'] and name in names
                 and type(row['bytes']) is int and 0 < row['bytes'] <= MAX_PACK
                 and isinstance(row['sha256'], str) and SHA256.fullmatch(row['sha256']),
                 'PRIVATE_CONTEXT_PACK')
            need(row['bytes'] <= remaining, 'PRIVATE_CONTEXT_PACK')
            remaining -= row['bytes']
            content = bounded_member(raw, archive, name, row['bytes'])
            need(len(content) == row['bytes'] and digest(content) == row['sha256'], 'PRIVATE_CONTEXT_PACK')
            members[name] = content
        need(set(names) == set(members) | {pin['manifest_path']}
             and control['intake_path'] in members
             and manifest.get('file_count') == len(members)
             and manifest.get('total_bytes') == sum(map(len, members.values())), 'PRIVATE_CONTEXT_PACK')
    template = decode(members[control['intake_path']])
    need(isinstance(template, dict) and set(template) == {'partial_research', 'requests', 'completed_tasks'}
         and isinstance(template['partial_research'], dict)
         and isinstance(template['requests'], list) and template['completed_tasks'] == [],
         'PRIVATE_CONTEXT_TEMPLATE')
    root.mkdir(exist_ok=False)
    for name, content in members.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as handle:
            handle.write(content)
    return template, {name: digest(content) for name, content in members.items()}


def current_intake(template, control, get, root, head, run_id, clock=utcnow):
    started = clock()
    observations = dict(master=get('branches/master'),
        historical_run=get('actions/runs/' + str(control['historical_run_id'])),
        issue=get('issues/670'), handoff=get('issues/comments/' + str(control['handoff_comment_id'])),
        receiving_run=get('actions/runs/' + str(run_id)))
    finished = clock()
    master, history, issue, handoff, receiving = (observations[k] for k in
        ('master', 'historical_run', 'issue', 'handoff', 'receiving_run'))
    need(master.get('commit', {}).get('sha') == head, 'PRIVATE_CONTEXT_HEAD')
    need(started <= finished and finished-started <= timedelta(minutes=5)
         and history.get('id') == control['historical_run_id']
         and type(history.get('run_attempt')) is int and history['run_attempt'] > 0
         and isinstance(history.get('head_sha'), str) and SHA1.fullmatch(history['head_sha'])
         and history.get('status') == 'completed'
         and history.get('conclusion') in ('success', 'failure', 'cancelled', 'timed_out',
                                          'neutral', 'skipped', 'action_required', 'stale')
         and issue.get('number') == 670
         and issue.get('html_url') == 'https://github.com/' + REPO + '/issues/670'
         and handoff.get('id') == control['handoff_comment_id']
         and handoff.get('issue_url') == 'https://api.github.com/repos/' + REPO + '/issues/670'
         and handoff.get('html_url') == issue['html_url'] + '#issuecomment-' + str(handoff['id'])
         and receiving.get('id') == run_id and receiving.get('run_attempt') == 1
         and receiving.get('head_sha') == head and receiving.get('status') == 'in_progress'
         and receiving.get('event') == 'workflow_dispatch'
         and receiving.get('path') == '.github/workflows/agent_board_manual.yml',
         'PRIVATE_CONTEXT_OBSERVATION')
    at, expiry = finished.isoformat(), (finished+timedelta(minutes=45)).isoformat()
    mission = board.mission_targets()
    payloads = dict(
        code=dict(repository=REPO, default_branch='master', master_sha=head, observed_at=at,
                  g0_run=dict(run_id=f"history-{history['id']}-{history['run_attempt']}",
                              head_sha=history['head_sha'], conclusion=history['conclusion'])),
        mission={k: mission[k] for k in ('mission_contract_id', 'mission_contract_sha256',
                                       'official_metric_mode', 'mission_contract_values')},
        control=dict(observed_at=at, handoff_ref=handoff['html_url'], issues=[
            dict(number=670, state=issue['state'], url=issue['html_url'], title=issue['title'])]))
    sources = {}
    for role, payload in payloads.items():
        path = root / '_current' / (role + '.json')
        board.write_json(path, payload)
        sources[role] = [dict(identity='hosted-context-observation:' + role,
            path=path.relative_to(root).as_posix(), sha256=board.file_hash(path),
            observed_at=at, available_at=at, collected_at=at, expires_at=expiry, status='VERIFIED')]
    intake = dict(observed_at=at, expires_at=expiry, sources=sources, **template)
    return intake, dict(capture_started_at=started.isoformat(), capture_completed_at=at,
                        observations=observations)


def output_pack(directory):
    entries = {p.relative_to(directory).as_posix(): p.read_bytes()
               for p in directory.rglob('*') if p.is_file() and not p.is_symlink()}
    need(0 < len(entries) <= MAX_MEMBERS and sum(map(len, entries.values())) <= MAX_PACK,
         'PRIVATE_CONTEXT_OUTPUT')
    entries['SHA256SUMS.json'] = encoded({name: dict(bytes=len(raw), sha256=digest(raw))
                                         for name, raw in sorted(entries.items())})
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, raw in sorted(entries.items()):
            archive.writestr(name, raw)
    value = stream.getvalue()
    need(len(value) <= MAX_PACK, 'PRIVATE_CONTEXT_OUTPUT')
    return value


def consume_private(inputs, drive, get, directory, head, config_hash, run_id, clock=utcnow,
                    progress=None):
    """Exactly one bounded original read and the existing public A0 consumption."""
    info = drive.check(inputs['context_control_file_id'], folder=False)
    raw_control = drive.read(inputs['context_control_file_id'], MAX_CONTROL)
    control = control_value(raw_control, inputs['context_control_sha256'])
    folder = control['analysis_folder_id']
    drive.check(folder, inputs['private_root_folder_id'])
    need(info.get('parents') == [folder], 'PRIVATE_CONTEXT_CONTROL')
    drive.check(control['input_bundle']['file_id'], folder, folder=False)
    raw_pack = drive.read(control['input_bundle']['file_id'], control['input_bundle']['bytes'])
    root, out = directory/'evidence', directory/'result'
    template, original_hashes = restore_pack(raw_pack, control, root)
    intake, observation = current_intake(template, control, get, root, head, run_id, clock)
    out.mkdir(exist_ok=False)
    intake_path = out/'intake.json'
    board.write_json(intake_path, intake)
    board.write_json(out/'github_observations.json', observation)
    (out/'transport_control.json').write_bytes(raw_control)
    for source in (root/'_current').iterdir():
        target = out/'evidence_current'/source.name
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(source.read_bytes())
    state = materializer.materialize(intake, root, now=clock(), code_sha=head)
    partial = state.get('context', {}).get('partial_research', {})
    need(partial.get('status') == 'ARCHIVAL_REFERENCES_VERIFIED'
         and board.digest(partial) == control['expected_context_sha256']
         and all(partial.get(k) is False for k in ('current_research_eligible', 'formal_a3',
              'er', 'a5', 'selector_eligible', 'historical_pit'))
         and state['authority']['research_allowed'] is False
         and state['g0']['status'] == 'UNKNOWN', 'PRIVATE_CONTEXT_REPLAY')
    state_path = out/'system_state.json'
    board.write_json(state_path, state)
    (out/'CURRENT_STATUS.md').write_text(materializer.projection(state), encoding='utf-8')
    result = board.run(SimpleNamespace(latest_run=str(root), output_dir=str(out/'agent_board'),
        system_state=str(state_path), canonical_inputs=str(intake_path), evidence_root=str(root),
        run_url=f'https://github.com/{REPO}/actions/runs/{run_id}', max_tasks=0))
    summary = board.read_json(out/'agent_board/board_summary.json')
    tasks = board.read_json(out/'agent_board/agent_task_queue.json')
    saved = board.read_json(state_path)
    replay = board.build_tasks(saved, root, board.contracts(), clock(), head, config_hash,
                              canonical_inputs=board.read_json(intake_path), evidence_root=root)
    need(summary['blockers'] == [] and tasks == replay
         and result['status'] in ('BLOCKED', 'PROPOSAL_ONLY')
         and all(board.file_hash(root/name) == sha for name, sha in original_hashes.items()),
         'PRIVATE_CONTEXT_REPLAY')
    materializer.verify_state(saved, board.read_json(intake_path), root, clock(), head)
    counts = {key: partial[key] for key in COUNTS}
    need(all(type(v) is int and v >= 0 for v in counts.values()), 'PRIVATE_CONTEXT_REPLAY')
    receipt = dict(schema_version='agent-board-private-context-consumption-v1', purpose=MODE,
        status='ARCHIVAL_CONTEXT_CONSUMED', created_at=clock().isoformat(), code_sha=head,
        run_id=run_id, run_attempt=1, control_sha256=digest(raw_control),
        input_pack=dict(control['input_bundle']), input_member_sha256=original_hashes,
        intake_sha256=board.file_hash(intake_path), state_sha256=board.file_hash(state_path),
        state_semantic_sha256=state['state_sha256'], context_semantic_sha256=board.digest(partial),
        counts=counts, board_status=result['status'], task_count=len(tasks),
        task_statuses=[t['status'] for t in tasks],
        task_queue_sha256=board.file_hash(out/'agent_board/agent_task_queue.json'),
        public_a0_consumer_ack=True, saved_state_replayed=True, source_bytes_unchanged=True,
        provider_calls=0, authority=CLOSED)
    board.write_json(out/'consumer_ack.json', receipt)
    # The private packet preserves this intake's original bytes, including
    # new control observations. They cannot later self-certify freshness.
    board.write_json(out/'original_input_manifest.json', original_hashes)
    need(get('branches/master').get('commit', {}).get('sha') == head, 'PRIVATE_CONTEXT_HEAD')
    payload = output_pack(out)
    if progress:
        progress('OUTPUT_WRITE_STARTED', digest(payload))
    published = drive.write(folder, payload, '.zip')
    need(published.get('sha256') == digest(payload) and published.get('bytes') == len(payload),
         'PRIVATE_CONTEXT_READBACK')
    if progress:
        progress('OUTPUT_READBACK_VERIFIED', digest(payload))
    publication = dict(schema_version='agent-board-private-context-publication-v1',
        purpose=MODE, code_sha=head, run_id=run_id, run_attempt=1, created_at=clock().isoformat(),
        output_pack=published, consumer_ack_sha256=board.file_hash(out/'consumer_ack.json'),
        state_semantic_sha256=state['state_sha256'], context_semantic_sha256=board.digest(partial),
        input_pack_sha256=digest(raw_pack), control_sha256=digest(raw_control),
        private_output_readback_verified=True, hosted_a0_reference_consumer_ack=True,
        counts=counts, task_count=len(tasks), blocked_task_count=sum(t['status']=='BLOCKED' for t in tasks),
        operational_source_or_a6_approval=False, authority=CLOSED)
    raw_publication = encoded(publication)
    if progress:
        progress('RECEIPT_WRITE_STARTED', digest(raw_publication))
    accepted = drive.write(folder, raw_publication, '.json')
    need(accepted.get('sha256') == digest(raw_publication)
         and accepted.get('bytes') == len(raw_publication), 'PRIVATE_CONTEXT_READBACK')
    # No private ID/path, issuer, request parameter or dynamically formed reason
    # is exposed. Hashes bind the private receiving evidence, not source admission.
    return dict(schema_version='agent-board-private-context-public-v1', purpose=MODE,
        status='PRIVATE_CONTEXT_READBACK_VERIFIED', reason_code='NONE', code_sha=head,
        phase='COMPLETE',
        run_id=run_id, run_attempt=1, counts=counts, task_count=len(tasks),
        blocked_task_count=publication['blocked_task_count'],
        control_sha256=digest(raw_control), input_pack_sha256=digest(raw_pack),
        output_pack_sha256=published['sha256'], private_receipt_sha256=accepted['sha256'],
        context_semantic_sha256=board.digest(partial),
        hosted_a0_reference_consumer_ack=True, private_output_readback_verified=True,
        operational_source_or_a6_approval=False, authority=CLOSED)


def main():
    os.umask(0o077)
    public = dict(schema_version='agent-board-private-context-public-v1', purpose=MODE,
        status='BLOCKED', reason_code='PRIVATE_CONTEXT_FAILED',
        hosted_a0_reference_consumer_ack=False, private_output_readback_verified=False,
        operational_source_or_a6_approval=False, authority=CLOSED)
    # Revoke previous success before any source access. The workflow uploads
    # this one file only; a private board manifest is never an Actions artifact.
    board.write_json(PUBLIC_PATH, public)
    try:
        head, config_hash = board.source_identity()
        inputs = event_inputs(os.environ, head)
        need(subprocess.run(['git', 'diff', '--quiet', 'HEAD', '--'],
                            cwd=board.REPO_ROOT, capture_output=True).returncode == 0,
             'PRIVATE_CONTEXT_HEAD')
        get = github_client(os.environ.get('GH_TOKEN'))
        need(get('branches/master').get('commit', {}).get('sha') == head, 'PRIVATE_CONTEXT_HEAD')

        def progress(phase, sha):
            # Safe recovery locator if a create-only write succeeded remotely
            # but its readback failed. Do not retry POST or claim an ACK.
            public.update(phase=phase, attempted_object_sha256=sha, code_sha=head,
                          run_id=int(os.environ['GITHUB_RUN_ID']), run_attempt=1)
            if phase == 'OUTPUT_READBACK_VERIFIED':
                public.update(output_pack_sha256=sha, output_pack_readback_verified=True)
            board.write_json(PUBLIC_PATH, public)

        with tempfile.TemporaryDirectory(prefix='r1000-private-context-',
                                         dir=os.environ.get('RUNNER_TEMP')) as tmp:
            directory = Path(tmp)
            drive = OwnerDrive(inputs['private_root_folder_id'], directory)
            complete = consume_private(inputs, drive, get, directory, head, config_hash,
                                       int(os.environ['GITHUB_RUN_ID']), progress=progress)
        # Cleanup belongs to this attempt's completion. A cleanup exception
        # cannot retain an already assigned success/ACK from inside the context.
        public = complete
    except Blocked as exc:
        public['reason_code'] = str(exc) if str(exc) in SAFE_REASONS else 'PRIVATE_CONTEXT_FAILED'
    except Refused:
        public['reason_code'] = 'PRIVATE_TRANSPORT_REFUSED'
    except Exception:
        # Provider, schema or filesystem messages may contain original values.
        # Preserve the safe failure class, never exception text or traceback.
        public['reason_code'] = 'PRIVATE_CONTEXT_FAILED'
    if public['reason_code'] != 'NONE':
        public.update(status='BLOCKED', hosted_a0_reference_consumer_ack=False,
                      private_output_readback_verified=False)
    board.write_json(PUBLIC_PATH, public)
    print(json.dumps(public, sort_keys=True))
    return 0 if public['status'] == 'PRIVATE_CONTEXT_READBACK_VERIFIED' else 2
