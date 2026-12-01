"""Offline transport/security boundaries over the real archived A3/A0 verifiers."""
import copy
from contextlib import ExitStack
import io
import json
import os
from pathlib import Path
import stat
import struct
import sys
import tempfile
import tracemalloc
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from system_state_materializer_smoke import StateTests
from tools import agent_board_private_context as p
from tools import run_agent_board as b


class Drive:
    def __init__(self, control, pack, failure=None):
        self.objects = {'control_file_123': control, 'bundle_file_123': pack}
        self.writes, self.checks, self.failure = [], [], failure

    def check(self, file_id, parent=None, folder=True):
        self.checks.append((file_id, parent, folder))
        if self.failure == 'owner':
            raise p.Refused('PRIVATE_TEST_SECRET_DO_NOT_PRINT')
        return dict(parents=['analysis_folder_123'])

    def read(self, file_id, limit=p.MAX_PACK):
        raw = self.objects[file_id]
        if len(raw) > limit:
            raise p.Refused('RESPONSE_SIZE')
        return raw

    def write(self, folder, raw, extension):
        self.writes.append((folder, raw, extension))
        if self.failure == 'readback':
            raise p.Refused('DRIVE_READBACK')
        if self.failure == 'receipt' and len(self.writes) == 2:
            raise p.Refused('PRIVATE_RECEIPT_NETWORK_FAILURE')
        return dict(file_id='stored_file_' + str(len(self.writes)),
                    bytes=len(raw), sha256=p.digest(raw))


class PrivateContextTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        self.fixture = StateTests('test_current_identity_and_semantic_determinism')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        f = self.fixture
        f.partial_archive()
        self.head, self.config = b.source_identity()
        partial = f.manifest['partial_research']
        names = [x['path'] for x in partial['indices'] + partial['artifacts']]
        self.members = {name: (f.root/name).read_bytes() for name in names}
        inventory = p.encoded({'SYNTHETIC_PRIVATE_MARKER': True})
        self.members['inventory.json'] = inventory
        request = dict(agent='A1', model=dict(name='synthetic-archival-test', version='v1'),
            parameters={'PRIVATE_REQUEST_NEVER_PUBLIC': True}, inputs=dict(source_inventory=dict(
                path='inventory.json', sha256=p.digest(inventory), status='VERIFIED',
                observed_at=f.at(-120), available_at=f.at(-110), collected_at=f.at(-100),
                expires_at=f.at(-60))))
        self.template = dict(partial_research=partial, requests=[request], completed_tasks=[])
        self.members['intake-template.json'] = p.encoded(self.template)
        self.control = dict(schema_version='agent-board-private-context-v1', purpose=p.MODE,
            analysis_folder_id='analysis_folder_123', intake_path='intake-template.json',
            historical_run_id=123, handoff_comment_id=456,
            expected_context_sha256=b.digest(f.state()['context']['partial_research']))
        self.rebuild()
        self.branch_reads = 0
        self.drift = False

    def rebuild(self, *, extra=None, duplicate=False, symlink=False):
        manifest = dict(schema_version='research-handoff-bundle-v1', research_only=True,
            production_activation_allowed=False, missing_inputs=[], file_count=len(self.members),
            total_bytes=sum(map(len, self.members.values())),
            files=[dict(path=name, bytes=len(raw), sha256=p.digest(raw))
                   for name, raw in sorted(self.members.items())])
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('handoff.manifest.json', p.encoded(manifest))
            for name, raw in self.members.items():
                archive.writestr(name, raw)
            if extra:
                archive.writestr(*extra)
            if duplicate:
                archive.writestr('inventory.json', self.members['inventory.json'])
            if symlink:
                link = zipfile.ZipInfo('link')
                link.create_system = 3
                link.external_attr = (stat.S_IFLNK | 0o777) << 16
                archive.writestr(link, 'inventory.json')
        self.pack = stream.getvalue()
        self.control['input_bundle'] = dict(file_id='bundle_file_123', bytes=len(self.pack),
            sha256=p.digest(self.pack), manifest_path='handoff.manifest.json')
        self.raw_control = p.encoded(self.control)
        self.inputs = dict(private_context_mode='true', private_root_folder_id='private_root_123',
            context_control_file_id='control_file_123', context_control_sha256=p.digest(self.raw_control),
            expected_context_head=self.head)

    def github(self, path):
        if path == 'branches/master':
            self.branch_reads += 1
            return dict(commit=dict(sha=('0'*40 if self.drift and self.branch_reads > 1 else self.head)))
        if path == 'actions/runs/123':
            return dict(id=123, run_attempt=1, head_sha=self.head, status='completed', conclusion='failure')
        if path == 'actions/runs/789':
            return dict(id=789, run_attempt=1, head_sha=self.head, status='in_progress',
                        event='workflow_dispatch', path='.github/workflows/agent_board_manual.yml')
        if path == 'issues/670':
            return dict(number=670, state='open', title='PRIVATE_CONTROL_TEST_MARKER',
                        html_url='https://github.com/'+p.REPO+'/issues/670')
        if path == 'issues/comments/456':
            return dict(id=456, issue_url='https://api.github.com/repos/'+p.REPO+'/issues/670',
                        html_url='https://github.com/'+p.REPO+'/issues/670#issuecomment-456')
        raise AssertionError(path)

    def consume(self, drive=None, progress=None):
        drive = drive or Drive(self.raw_control, self.pack)
        result = p.consume_private(self.inputs, drive, self.github, self.directory,
            self.head, self.config, 789, progress=progress)
        return result, drive

    def run_private_cli(self, drive, temporary_directory=None):
        path = self.directory/'event.json'
        path.write_bytes(p.encoded(dict(inputs=self.inputs)))
        env = dict(GITHUB_EVENT_PATH=str(path), GITHUB_ACTIONS='true', GITHUB_EVENT_NAME='workflow_dispatch',
            GITHUB_REPOSITORY=p.REPO, GITHUB_REF='refs/heads/master', GITHUB_RUN_ATTEMPT='1',
            GITHUB_RUN_ID='789', GITHUB_SHA=self.head, GH_TOKEN='synthetic-test-only', RUNNER_TEMP=str(self.directory))
        stream = io.StringIO()
        with ExitStack() as stack:
            for context in (patch.dict(os.environ, env),
                            patch.object(p, 'PUBLIC_PATH', self.directory/'public.json'),
                            patch.object(p.subprocess, 'run', return_value=SimpleNamespace(returncode=0)),
                            patch.object(p.board, 'source_identity', return_value=(self.head,self.config)),
                            patch.object(p, 'github_client', return_value=self.github),
                            patch.object(p, 'OwnerDrive', return_value=drive),
                            patch('sys.stdout', stream)):
                stack.enter_context(context)
            if temporary_directory is not None:
                stack.enter_context(patch.object(p.tempfile, 'TemporaryDirectory', temporary_directory))
            code = p.main()
        return code, json.loads((self.directory/'public.json').read_text()), stream.getvalue()

    def test_actual_public_a0_accepts_archive_and_keeps_expired_task_blocked(self):
        result, drive = self.consume()
        self.assertEqual(result['status'], 'PRIVATE_CONTEXT_READBACK_VERIFIED')
        self.assertEqual((result['task_count'], result['blocked_task_count']), (1, 1))
        self.assertTrue(result['hosted_a0_reference_consumer_ack'])
        self.assertFalse(any(result['authority'].values()))
        self.assertEqual(len(drive.writes), 2)
        private = json.loads(drive.writes[1][1])
        self.assertEqual(result['private_receipt_sha256'], p.digest(drive.writes[1][1]))
        self.assertEqual(private['output_pack']['sha256'], p.digest(drive.writes[0][1]))
        with zipfile.ZipFile(io.BytesIO(drive.writes[0][1])) as archive:
            self.assertIsNone(archive.testzip())
            sums = json.loads(archive.read('SHA256SUMS.json'))
            for name, meta in sums.items():
                self.assertEqual(p.digest(archive.read(name)), meta['sha256'])
            self.assertTrue(any(name.startswith('evidence_current/') for name in sums))
            queue = json.loads(archive.read('agent_board/agent_task_queue.json'))
            self.assertEqual(queue[0]['status'], 'BLOCKED')
        text = json.dumps(result)
        for value in ('PRIVATE_REQUEST_NEVER_PUBLIC', 'PRIVATE_CONTROL_TEST_MARKER',
                      'analysis_folder_123', 'control_file_123', 'bundle_file_123', 'CIK:'):
            self.assertNotIn(value, text)

    def test_event_is_bound_to_current_default_branch_and_first_attempt(self):
        path = self.directory/'event.json'
        path.write_bytes(p.encoded(dict(inputs=self.inputs)))
        env = dict(GITHUB_EVENT_PATH=str(path), GITHUB_ACTIONS='true', GITHUB_EVENT_NAME='workflow_dispatch',
            GITHUB_REPOSITORY=p.REPO, GITHUB_REF='refs/heads/master', GITHUB_RUN_ATTEMPT='1',
            GITHUB_RUN_ID='789', GITHUB_SHA=self.head)
        self.assertEqual(p.event_inputs(env, self.head), self.inputs)
        for key, value in [('GITHUB_REF', 'refs/heads/unreviewed'), ('GITHUB_RUN_ATTEMPT', '2'),
                           ('GITHUB_SHA', '0'*40), ('INPUT_CONTEXT_CONTROL_FILE_ID', 'private')]:
            with self.subTest(key=key), self.assertRaises(p.Blocked):
                p.event_inputs({**env, key:value}, self.head)

    def test_bad_control_hash_never_writes(self):
        self.inputs['context_control_sha256'] = '0'*64
        drive = Drive(self.raw_control, self.pack)
        with self.assertRaises(p.Blocked):
            self.consume(drive)
        self.assertEqual(drive.writes, [])

    def test_bad_pack_hash_never_restores_or_writes(self):
        drive = Drive(self.raw_control, self.pack+b'changed')
        with self.assertRaises((p.Blocked, p.Refused)):
            self.consume(drive)
        self.assertFalse((self.directory/'evidence').exists())
        self.assertEqual(drive.writes, [])

    def test_unsafe_extra_duplicate_and_link_members_are_refused_before_restore(self):
        variants = [dict(extra=('../escape', b'x')), dict(extra=('unlisted', b'x')),
                    dict(duplicate=True), dict(symlink=True)]
        for variant in variants:
            with self.subTest(variant=variant):
                self.rebuild(**variant)
                with self.assertRaises(p.Blocked):
                    p.restore_pack(self.pack, self.control, self.directory/'evidence')
                self.assertFalse((self.directory/'evidence').exists())

    def test_uncompressed_budget_is_checked_before_extraction(self):
        self.members['padding'] = b'x'*(p.MAX_PACK+1)
        self.rebuild()
        with self.assertRaises(p.Blocked):
            p.restore_pack(self.pack, self.control, self.directory/'evidence')
        self.assertFalse((self.directory/'evidence').exists())

    def test_forged_small_zip_member_cannot_hide_large_deflate_expansion(self):
        # Both headers and the handoff manifest agree on a valid one-byte
        # prefix, while the actual compressed stream expands to 32 MiB.
        template = p.encoded(dict(partial_research={}, requests=[], completed_tasks=[]))
        members = {'intake-template.json': template, 'padding': b'x'}
        manifest = dict(schema_version='research-handoff-bundle-v1', research_only=True,
            production_activation_allowed=False, missing_inputs=[], file_count=2,
            total_bytes=sum(map(len, members.values())),
            files=[dict(path=name, bytes=len(raw), sha256=p.digest(raw))
                   for name, raw in members.items()])
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('handoff.manifest.json', p.encoded(manifest))
            archive.writestr('intake-template.json', template)
            archive.writestr('padding', b'x'*(32*1024*1024))
        with zipfile.ZipFile(io.BytesIO(stream.getvalue())) as archive:
            local = archive.getinfo('padding').header_offset
            central = archive.start_dir
        raw = bytearray(stream.getvalue())
        crc = zlib.crc32(b'x') & 0xffffffff
        struct.pack_into('<I', raw, local+14, crc)
        struct.pack_into('<I', raw, local+22, 1)
        while raw[central:central+4] == b'PK\x01\x02':
            name_size, extra_size, comment_size = struct.unpack_from('<HHH', raw, central+28)
            name = raw[central+46:central+46+name_size]
            if name == b'padding':
                struct.pack_into('<I', raw, central+16, crc)
                struct.pack_into('<I', raw, central+24, 1)
                break
            central += 46+name_size+extra_size+comment_size
        else:
            self.fail('padding central-directory entry missing')
        forged = bytes(raw)
        with zipfile.ZipFile(io.BytesIO(forged)) as archive:
            self.assertEqual(archive.getinfo('padding').file_size, 1)
            self.assertLess(sum(info.file_size for info in archive.infolist()), 1024)
        control = copy.deepcopy(self.control)
        control['input_bundle'].update(bytes=len(forged), sha256=p.digest(forged))
        blocked = False
        tracemalloc.start()
        try:
            try:
                p.restore_pack(forged, control, self.directory/'evidence')
            except p.Blocked:
                blocked = True
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        self.assertLess(peak, 8*1024*1024, 'hidden expansion allocated beyond the bounded read')
        self.assertTrue(blocked, 'a valid prefix does not certify the complete deflate stream')
        self.assertFalse((self.directory/'evidence').exists())

    def test_template_cannot_supply_current_sources_or_authority(self):
        self.template['sources'] = {'actual_broker': []}
        self.members['intake-template.json'] = p.encoded(self.template)
        self.rebuild()
        with self.assertRaises(p.Blocked):
            p.restore_pack(self.pack, self.control, self.directory/'evidence')

    def test_original_reference_hash_mismatch_stays_closed(self):
        name = self.template['partial_research']['artifacts'][0]['path']
        self.members[name] = b'{}'
        self.rebuild()
        drive = Drive(self.raw_control, self.pack)
        with self.assertRaises(p.Blocked):
            self.consume(drive)
        self.assertEqual(drive.writes, [])

    def test_master_drift_before_publication_prevents_writes(self):
        self.drift = True
        drive = Drive(self.raw_control, self.pack)
        with self.assertRaises(p.Blocked):
            self.consume(drive)
        self.assertEqual(drive.writes, [])

    def test_uncertain_readback_preserves_hash_and_does_not_retry_or_ack(self):
        progress = []
        drive = Drive(self.raw_control, self.pack, failure='readback')
        with self.assertRaises(p.Refused):
            self.consume(drive, lambda phase, sha: progress.append((phase, sha)))
        self.assertEqual(len(drive.writes), 1)
        self.assertEqual(progress, [('OUTPUT_WRITE_STARTED', p.digest(drive.writes[0][1]))])

    def test_cleanup_failure_revokes_completed_consumer_success(self):
        original = tempfile.TemporaryDirectory
        cleaned = []

        class CleanupFailure:
            def __init__(self, *args, **kwargs):
                self.inner = original(*args, **kwargs)

            def __enter__(self):
                return self.inner.__enter__()

            def __exit__(self, *args):
                self.inner.__exit__(*args)
                cleaned.append(self.inner.name)
                raise PermissionError('PRIVATE_CLEANUP_MARKER')

        drive = Drive(self.raw_control, self.pack)
        code, public, stdout = self.run_private_cli(drive, CleanupFailure)
        self.assertEqual(len(drive.writes), 2, 'the real consumer completed both private writes')
        self.assertEqual(len(cleaned), 1)
        self.assertFalse(Path(cleaned[0]).exists())
        self.assertEqual(code, 2)
        self.assertEqual(public['status'], 'BLOCKED')
        self.assertEqual(public['reason_code'], 'PRIVATE_CONTEXT_FAILED')
        self.assertFalse(public['hosted_a0_reference_consumer_ack'])
        self.assertFalse(public['private_output_readback_verified'])
        self.assertNotIn('PRIVATE_CLEANUP_MARKER', stdout)

    def test_receipt_write_failure_keeps_verified_output_locator_without_retry(self):
        drive = Drive(self.raw_control, self.pack, failure='receipt')
        code, public, stdout = self.run_private_cli(drive)
        self.assertEqual(len(drive.writes), 2, 'a failed create-only receipt is never retried')
        self.assertEqual([item[2] for item in drive.writes], ['.zip', '.json'])
        self.assertEqual(code, 2)
        self.assertEqual(public['status'], 'BLOCKED')
        self.assertEqual(public['reason_code'], 'PRIVATE_TRANSPORT_REFUSED')
        self.assertEqual(public['phase'], 'RECEIPT_WRITE_STARTED')
        self.assertEqual(public['attempted_object_sha256'], p.digest(drive.writes[1][1]))
        self.assertEqual(public['output_pack_sha256'], p.digest(drive.writes[0][1]))
        self.assertIs(public['output_pack_readback_verified'], True)
        self.assertFalse(public['hosted_a0_reference_consumer_ack'])
        self.assertFalse(public['private_output_readback_verified'])
        for marker in ('PRIVATE_RECEIPT_NETWORK_FAILURE', 'analysis_folder_123', 'stored_file_',
                       'PRIVATE_REQUEST_NEVER_PUBLIC', 'CIK:'):
            self.assertNotIn(marker, stdout)

    def test_failure_cli_never_emits_dynamic_private_exception(self):
        path = self.directory/'event.json'
        path.write_bytes(p.encoded(dict(inputs=self.inputs)))
        env = dict(GITHUB_EVENT_PATH=str(path), GITHUB_ACTIONS='true', GITHUB_EVENT_NAME='workflow_dispatch',
            GITHUB_REPOSITORY=p.REPO, GITHUB_REF='refs/heads/master', GITHUB_RUN_ATTEMPT='1',
            GITHUB_RUN_ID='789', GITHUB_SHA=self.head, GH_TOKEN='synthetic-test-only', RUNNER_TEMP=str(self.directory))
        stream = io.StringIO()
        with patch.dict(os.environ, env), patch.object(p, 'PUBLIC_PATH', self.directory/'public.json'), \
             patch.object(p.subprocess, 'run', return_value=SimpleNamespace(returncode=0)), \
             patch.object(p.board, 'source_identity', return_value=(self.head,self.config)), \
             patch.object(p, 'github_client', return_value=self.github), \
             patch.object(p, 'OwnerDrive', side_effect=p.Refused('PRIVATE_TEST_SECRET_DO_NOT_PRINT')), \
             patch('sys.stdout', stream):
            result = p.main()
        self.assertEqual(result, 2)
        public = json.loads((self.directory/'public.json').read_text())
        self.assertFalse(public['hosted_a0_reference_consumer_ack'])
        self.assertEqual(public['reason_code'], 'PRIVATE_TRANSPORT_REFUSED')
        self.assertNotIn('PRIVATE_TEST_SECRET_DO_NOT_PRINT', stream.getvalue())

    def test_workflow_keeps_private_inputs_and_outputs_out_of_public_legacy_path(self):
        import yaml
        workflow = yaml.safe_load((b.REPO_ROOT/'.github/workflows/agent_board_manual.yml').read_text())
        job = workflow['jobs']['agent_board']
        self.assertIn("github.ref == 'refs/heads/master'", job['if'])
        steps = {step.get('name'):step for step in job['steps']}
        self.assertIn('!inputs.private_context_mode', steps['Build Agent Board']['if'])
        self.assertIn('!inputs.private_context_mode', steps['Upload Agent Board artifact']['if'])
        private = steps['Consume archived Context privately']
        self.assertEqual(private['run'], 'python tools/run_agent_board.py --private-context-event')
        self.assertEqual(set(private['env']), {'GH_TOKEN','MACRO_DRIVE_CONFIG'})
        self.assertEqual(steps['Upload private Context status only']['with']['path'],
                         'outputs/agent_board_public/receipt.json')


def main():
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(PrivateContextTests))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
