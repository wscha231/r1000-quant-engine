#!/usr/bin/env python3
"""Synthetic offline invariants for the canonical system-state intake boundary."""
import argparse
import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools import materialize_system_state as m
from tools import run_agent_board as b


class StateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.now = datetime.now(timezone.utc)
        self.sha, self.config = b.source_identity()
        self.manifest = dict(observed_at=self.at(-1), expires_at=self.at(30), sources={})
        mission = b.mission_targets()
        self.put('mission', {k: mission[k] for k in ('mission_contract_id', 'mission_contract_sha256',
            'official_metric_mode', 'mission_contract_values')})
        self.put('code', dict(repository=m.REPOSITORY, default_branch='master', master_sha=self.sha,
            observed_at=self.at(-1), g0_run=dict(run_id='history-123-1',head_sha=self.sha,conclusion='failure')))
        self.put('control', dict(observed_at=self.at(-1), handoff_ref='SYNTHETIC', issues=[
            dict(number=531,state='open',url='https://github.com/'+m.REPOSITORY+'/issues/531')]))
        self.put('current_status', 'Status snapshot: `2026-01-01 10:05 KST` (`2026-01-01 01:05 UTC`)')
        self.put('quality', dict(schema='long-history-quality-v1',status='PARTIAL_COVERAGE',
            eligible_for_selector=False,as_of=self.at(-30), provider_failures={},
            provider_coverage_gaps={'sec/fixture':'OFFICIAL_COVERAGE_GAP'}))
        self.put('catalog', dict(schema='long-history-catalog-v1',run_id='history-123-1',
            created_at=self.at(-25),code_sha=self.sha,eligible_for_selector=False,
            datasets={'current/fixture':dict(latest='2026-08-01',status='COLLECTED',evidence='current_only',normalized='a'*64)}))
        self.put('commit', dict(schema='long-history-commit-v1',run_id='history-123-1',
            created_at=self.at(-20),catalog=self.hash('catalog')))
        self.put('execution', dict(schema='long-history-execution-v1',run_id='history-123-1',
            created_at=self.at(-15),catalog_sha256=self.hash('catalog'),commit_sha256=self.hash('commit'),
            eligible_for_selector=False,quality_status='PARTIAL_COVERAGE',consumer_rows=2,
            study_recomputed_from_drive=True,reports={'quality.json':self.hash('quality')}))
        self.put('drive_readback', dict(catalog_sha256=self.hash('catalog'),commit_sha256=self.hash('commit'),
            execution_receipt_sha256=self.hash('execution'),quality_status='PARTIAL_COVERAGE',
            consumer='VERIFIED_SQL_RESEARCH_CACHE',remote_verified=True,study_recomputed_from_drive=True,
            eligible_for_selector=False,consumer_rows=2))

    def at(self, minutes):
        return (self.now+timedelta(minutes=minutes)).isoformat()

    def put(self, role, value):
        p=self.root/(role+'.json')
        p.write_text(value if isinstance(value,str) else json.dumps(value),encoding='utf-8')
        self.manifest['sources'][role]=[dict(path=p.name,identity='fixture:'+role,sha256=b.file_hash(p),
            observed_at=self.at(-40),available_at=self.at(-10),collected_at=self.at(-5),
            expires_at=self.at(30),status='VERIFIED')]

    def hash(self,role):
        return self.manifest['sources'][role][0]['sha256']

    def payload(self,role):
        return json.loads((self.root/(role+'.json')).read_text())

    def state(self):
        return m.materialize(self.manifest,self.root,self.now,self.sha)

    def partial_archive(self, name='one', *, issuer='CIK:0000000001',
                        generation='a'*64, rowset='b'*64, period='2026-08-31', nested_ref=None):
        """Real partial validators over synthetic archival bytes, never admission."""
        from a3_candidate_packet_v1_smoke import partial_fixture
        from research import a3_candidate_packet_v1 as a3
        from research import candidate_registry_v1 as registry
        cutoff = '2026-09-19T04:00:00+00:00'

        def financial_change(financial):
            financial['periods'][0]['period'] = period
            if nested_ref is not None:
                financial['unconsumed_upstream_ref'] = copy.deepcopy(nested_ref)

        packet, original = partial_fixture(issuer,
            receipt_change=lambda r: r.update(data_generation_id=generation,
                manifest_sha256=generation, row_set_sha256=rowset),
            financial_change=financial_change,
            snapshot_change=lambda s: s['rows'][0].update(observation_period=period))
        blobs = {(name+':'+aid, sha): raw for (aid, sha), raw in original.items()}
        for ref in packet['artifacts'].values():
            ref['artifact_id'] = name+':'+ref['artifact_id']

        def put(aid, value):
            raw = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
            sha = hashlib.sha256(raw).hexdigest()
            blobs[(aid, sha)] = raw
            return dict(artifact_id=aid, sha256=sha, available_at='2026-09-19T01:10:00Z',
                collected_at='2026-09-19T01:10:00Z', expires_at='2026-09-20T00:00:00Z')

        result = a3.evaluate_partial_research_reference(packet, cutoff,
            lambda aid, sha: blobs[(aid, sha)])
        entry = dict(issuer_id=issuer, partial_packet_ref=put(name+':PACKET', packet),
            partial_result_ref=put(name+':RESULT', result))
        index = registry.build_partial_reference_index([entry], cutoff=cutoff,
            artifact_resolver=lambda aid, sha: blobs[(aid, sha)])
        self.assertEqual(index['reference_verified_count'], 1)
        archive = self.manifest.setdefault('partial_research', {'indices': [], 'artifacts': []})
        directory = self.root/'archive'/name
        directory.mkdir(parents=True)
        for i, ((aid, sha), raw) in enumerate(sorted(blobs.items())):
            path = directory/(str(i)+'.json')
            path.write_bytes(raw)
            archive['artifacts'].append(dict(artifact_id=aid, sha256=sha,
                path=path.relative_to(self.root).as_posix()))
        path = directory/'index.json'
        b.write_json(path, index)
        descriptor = dict(identity='fixture:index:'+name, path=path.relative_to(self.root).as_posix(),
            sha256=b.file_hash(path), observed_at=cutoff, available_at=cutoff, collected_at=cutoff,
            expires_at='2026-09-20T00:00:00Z', status='VERIFIED')
        archive['indices'].append(descriptor)
        return descriptor, index

    def replace_partial_index(self, descriptor, index):
        """Rehash a changed index so a test exercises replay, not only byte hash."""
        unsigned = {k: v for k, v in index.items() if k != 'index_sha256'}
        index['index_sha256'] = hashlib.sha256(json.dumps(unsigned, sort_keys=True,
            separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()).hexdigest()
        path = self.root/descriptor['path']
        b.write_json(path, index)
        descriptor['sha256'] = b.file_hash(path)

    def assert_partial_blocked(self):
        state = self.state()
        archive = state['context']['partial_research']
        self.assertEqual(archive['status'], 'BLOCKED')
        self.assertEqual(archive['records'], [])
        for name in ('input_count', 'issuer_count', 'generation_count', 'referenced_row_count',
                     'referenced_period_count', 'expired_input_count'):
            self.assertEqual(archive[name], 0)
        self.assertTrue(archive['blockers'])
        return state

    def test_partial_archive_is_optional_and_failure_is_scoped(self):
        original = self.state()
        self.assertNotIn('partial_research', original['context'])
        descriptor, _ = self.partial_archive()
        (self.root/descriptor['path']).write_text('{}', encoding='utf-8')
        blocked = self.assert_partial_blocked()
        for key in ('authority', 'data', 'g0', 'books', 'regime', 'blockers'):
            self.assertEqual(blocked[key], original[key])
        self.assertEqual(blocked['context']['thesis'], original['context']['thesis'])
        self.assertEqual(blocked['context']['blockers'], original['context']['blockers'])

    def test_partial_archive_preserves_expiry_and_never_grants_current_authority(self):
        self.manifest['sources'].pop('execution')
        original = self.state()
        descriptor, index = self.partial_archive()
        before = {p.relative_to(self.root).as_posix(): b.file_hash(p)
                  for p in (self.root/'archive').rglob('*.json')}
        state = self.state()
        archive = state['context']['partial_research']
        self.assertEqual(archive['status'], 'ARCHIVAL_REFERENCES_VERIFIED')
        self.assertEqual(archive['input_count'], 1)
        self.assertEqual(archive['expired_input_count'], 1)
        self.assertEqual(archive['source_descriptors'], [descriptor])
        row = archive['records'][0]
        self.assertEqual(row['expiry_state'], 'EXPIRED')
        self.assertEqual(row['original_cutoff'], index['cutoff'])
        self.assertEqual(row['partial_packet_ref'], index['records'][0]['partial_packet_ref'])
        self.assertEqual(row['partial_result_ref'], index['records'][0]['partial_result_ref'])
        self.assertEqual(row['upstream_artifact_refs'], index['records'][0]['upstream_artifact_refs'])
        for key in ('current_research_eligible', 'formal_a3', 'er', 'a5', 'selector_eligible', 'historical_pit'):
            self.assertIs(archive[key], False)
        self.assertEqual(state['authority'], original['authority'])
        self.assertFalse(state['authority']['research_allowed'])
        self.assertEqual(state['context']['thesis'], 'UNKNOWN')
        self.assertEqual(before, {p.relative_to(self.root).as_posix(): b.file_hash(p)
                         for p in (self.root/'archive').rglob('*.json')})
        second = m.materialize(copy.deepcopy(self.manifest), self.root,
            self.now+timedelta(seconds=1), self.sha)
        self.assertEqual(state['state_sha256'], second['state_sha256'])

    def test_partial_archive_keeps_distinct_periods_of_same_issuer(self):
        self.partial_archive('ge_p1', period='2025-12-31')
        self.partial_archive('ge_p2', rowset='c'*64, period='2026-06-30')
        self.partial_archive('other', issuer='CIK:0000000002', generation='d'*64, rowset='e'*64)
        archive = self.state()['context']['partial_research']
        self.assertEqual(archive['status'], 'ARCHIVAL_REFERENCES_VERIFIED')
        self.assertEqual(archive['input_count'], 3)
        self.assertEqual(archive['issuer_count'], 2)
        self.assertEqual(archive['generation_count'], 2)
        self.assertEqual(archive['referenced_row_count'], 30)
        self.assertEqual(archive['referenced_period_count'], 3)
        self.assertEqual(archive['expired_input_count'], 3)
        ge = [row for row in archive['records'] if row['issuer_id'] == 'CIK:0000000001']
        self.assertEqual({r['latest_period_end'] for r in ge}, {'2025-12-31', '2026-06-30'})
        self.assertEqual({r['row_set_sha256'] for r in ge}, {'b'*64, 'c'*64})

    def test_partial_archive_rejects_duplicate_evidence_across_indices(self):
        self.partial_archive('first')
        self.partial_archive('second')
        self.assert_partial_blocked()

    def test_partial_archive_rejects_immutable_artifact_identity_conflict(self):
        self.partial_archive()
        archive = self.manifest['partial_research']
        conflict = copy.deepcopy(archive['artifacts'][0])
        conflict['sha256'] = '0'*64
        archive['artifacts'].append(conflict)
        self.assert_partial_blocked()

    def test_partial_archive_binds_nested_unconsumed_identity_across_indices(self):
        self.partial_archive('first', nested_ref=dict(artifact_id='SHARED:UNCONSUMED', sha256='1'*64))
        self.partial_archive('second', rowset='c'*64,
            nested_ref=dict(artifact_id='SHARED:UNCONSUMED', sha256='2'*64))
        state = self.assert_partial_blocked()
        self.assertIn('partial_research_immutable_id_conflict',
            state['context']['partial_research']['blockers'])

    def test_partial_archive_rehashed_index_cannot_expand_authority(self):
        descriptor, index = self.partial_archive()
        index['economic_consumption_allowed'] = True
        self.replace_partial_index(descriptor, index)
        self.assert_partial_blocked()

    def test_partial_archive_replays_nested_results_after_rehash(self):
        descriptor, index = self.partial_archive()
        row = index['records'][0]
        result_ref = row['partial_result_ref']
        locator = next(x for x in self.manifest['partial_research']['artifacts']
                       if x['artifact_id'] == result_ref['artifact_id'])
        path = self.root/locator['path']
        result = b.read_json(path)
        result['a5'] = True
        b.write_json(path, result)
        locator['sha256'] = result_ref['sha256'] = b.file_hash(path)
        for ref in row['resolved_blob_refs']:
            if ref['artifact_id'] == result_ref['artifact_id']:
                ref.update(sha256=result_ref['sha256'], bytes=path.stat().st_size)
        self.replace_partial_index(descriptor, index)
        self.assert_partial_blocked()

    def test_partial_archive_rejects_future_and_unsafe_index_descriptors(self):
        descriptor, _ = self.partial_archive()
        original = copy.deepcopy(descriptor)
        for updates in (dict(path='../outside.json'),
                        dict(observed_at=self.at(1), available_at=self.at(1),
                             collected_at=self.at(1), expires_at=self.at(30))):
            with self.subTest(updates=updates):
                descriptor.clear(); descriptor.update(original); descriptor.update(updates)
                self.assert_partial_blocked()

    def test_public_board_revalidates_partial_archived_bytes(self):
        self.partial_archive()
        state = self.state()
        tasks = b.build_tasks(state, self.root, b.contracts(), self.now, self.sha, self.config,
            canonical_inputs=self.manifest, evidence_root=self.root)
        self.assertEqual(tasks, [])
        locator = self.manifest['partial_research']['artifacts'][0]
        (self.root/locator['path']).write_text('{}', encoding='utf-8')
        with self.assertRaisesRegex(b.ContractError, 'state_sources_changed'):
            b.build_tasks(state, self.root, b.contracts(), self.now, self.sha, self.config,
                canonical_inputs=self.manifest, evidence_root=self.root)

    def test_current_identity_and_semantic_determinism(self):
        first=self.state()
        second=m.materialize(copy.deepcopy(self.manifest),self.root,self.now+timedelta(seconds=1),self.sha)
        self.assertEqual(first['state_sha256'],second['state_sha256'])
        self.assertNotEqual(first['generated_at'],second['generated_at'])
        self.assertEqual(first['master_sha'],self.sha)
        self.assertEqual(first['mission']['mission_contract_sha256'],b.mission_targets()['mission_contract_sha256'])
        self.assertEqual(m.verify_state(first,self.manifest,self.root,self.now,self.sha)['state_sha256'],first['state_sha256'])

    def test_newer_master_invalidates_saved_state(self):
        old=self.state(); code=self.payload('code');code['master_sha']='a'*40;self.put('code',code)
        with self.assertRaisesRegex(b.ContractError,'state_sources_changed'):
            m.verify_state(old,self.manifest,self.root,self.now,self.sha)

    def test_newer_execution_invalidates_saved_state(self):
        old=self.state();ex=self.payload('execution');ex['run_id']='history-newer-1';self.put('execution',ex)
        with self.assertRaisesRegex(b.ContractError,'state_sources_changed'):
            m.verify_state(old,self.manifest,self.root,self.now,self.sha)
        self.assertEqual(self.state()['data']['g0_status'],'BLOCKED')

    def test_mission_change_blocks_reuse(self):
        old=self.state();mission=self.payload('mission');mission['mission_contract_sha256']='f'*64;self.put('mission',mission)
        with self.assertRaises(b.ContractError):m.verify_state(old,self.manifest,self.root,self.now,self.sha)
        state=self.state();self.assertEqual(state['mission']['status'],'BLOCKED');self.assertFalse(state['authority']['research_allowed'])

    def test_missing_actual_does_not_block_model_research(self):
        state=self.state()
        self.assertEqual(state['books']['actual_broker']['status'],'UNKNOWN')
        self.assertFalse(state['authority']['account_rebalance_allowed'])
        self.assertTrue(state['authority']['research_allowed'])
        self.assertTrue(state['authority']['model_portfolio_allowed'])
        self.assertEqual(state['books']['model_portfolio']['claim_boundary'],'NOT_ACTUAL_HOLDINGS')

    def test_first_model_proposal_is_not_approved_target(self):
        state=self.state();self.assertEqual(state['books']['approved_target']['status'],'UNKNOWN')
        self.assertTrue(state['authority']['model_portfolio_allowed'])
        self.assertFalse(state['authority']['target_mutation_allowed'])
        self.assertEqual(state['books']['verified_paper']['status'],'UNKNOWN')
        self.assertEqual(state['regime']['status'],'UNKNOWN')

    def test_account_scope_classification_never_changes_source_or_domain_status(self):
        state = self.state()
        self.assertEqual(set(state['context']['account_only_blockers']), {
            role + ':source_missing' for role in b.A5_ACCOUNT_SOURCE_ROLES})
        self.assertIn('model_portfolio:source_missing', state['context']['blockers'])
        self.assertIn('HISTORICAL_R1000_PIT_UNCERTIFIED', state['context']['blockers'])
        self.assertEqual(state['context']['thesis'], 'UNKNOWN')
        self.assertFalse(state['authority']['account_rebalance_allowed'])
        state['context']['account_only_blockers'] = ['HISTORICAL_R1000_PIT_UNCERTIFIED']
        self.assertNotIn('HISTORICAL_R1000_PIT_UNCERTIFIED', b.account_only_blockers(state))

    def test_unknown_account_reason_is_not_filtered_as_a_known_missing_source(self):
        state = self.state()
        state['source_status']['actual_broker']['reason'] = 'unknown_domain_failure'
        self.assertNotIn('actual_broker:unknown_domain_failure', b.account_only_blockers(state))

    def test_partial_readback_and_failure_are_independent(self):
        data=self.state()['data']
        self.assertEqual(data['g0_status'],'PARTIAL_COVERAGE')
        self.assertEqual(data['drive_readback_status'],'VERIFIED')
        self.assertEqual(data['workflow_conclusion'],'failure')
        self.assertFalse(data['eligible_for_selector'])
        self.assertFalse(self.state()['authority']['selector_allowed'])

    def test_missing_or_closed_issue_is_not_membership_certification(self):
        for issues in ([],[dict(number=531,state='closed',url='https://github.com/'+m.REPOSITORY+'/issues/531')]):
            control=self.payload('control');control['issues']=issues;self.put('control',control)
            data=self.state()['data']
            for key in ('official_r1000_membership_proven','historical_universe_pit_clean','final_8y_certification_allowed'):
                self.assertFalse(data[key])
            self.assertEqual(data['universe_evidence_class'],'PROXY_CURRENT_SNAPSHOT_HISTORY')

    def test_current_status_never_retimestamped_by_master(self):
        state=self.state();self.assertEqual(state['context']['current_status_freshness'],'STALE')
        self.assertEqual(state['context']['current_status_as_of'],'2026-01-01T01:05:00+00:00')
        self.assertIsNone(state['data']['data_as_of'])
        self.assertEqual(state['data']['dataset_as_of']['current/fixture']['latest'],'2026-08-01')

    def test_malformed_and_conflicting_books_block(self):
        self.put('actual_broker','{"x":1,"x":2}')
        self.assertEqual(self.state()['books']['actual_broker']['status'],'BLOCKED')
        self.put('actual_broker',dict(status='VERIFIED'))
        self.manifest['sources']['actual_broker']*=2
        self.assertEqual(self.state()['books']['actual_broker']['reason'],'conflicting_sources')

    def test_simulation_or_self_report_never_promotes_book(self):
        for role in m.BOOKS+('regime',):
            self.put(role,dict(status='VERIFIED',as_of=self.at(-2),book_kind='SIMULATION'))
        state=self.state()
        for role in m.BOOKS:self.assertEqual(state['books'][role]['status'],'BLOCKED')
        self.assertEqual(state['regime']['status'],'BLOCKED')

    def test_blocked_regime_reason_is_in_state_and_projection(self):
        self.put('regime',dict(status='VERIFIED',as_of=self.at(-2)))
        state=self.state()
        blocker='regime:accepted_domain_receipt_verifier_not_bound'
        self.assertEqual(state['regime']['status'],'BLOCKED')
        self.assertIn(blocker,state['blockers'])
        self.assertIn(blocker,state['context']['blockers'])
        self.assertIn('- '+blocker,m.projection(state))

    def test_readback_requires_verified_sql_consumer_marker(self):
        for value in (None,'','SQL_RESEARCH_CACHE','VERIFIED_SQL_RESEARCH_CACHE_EXTRA'):
            with self.subTest(value=value):
                readback=self.payload('drive_readback')
                if value is None:
                    readback.pop('consumer',None)
                else:
                    readback['consumer']=value
                self.put('drive_readback',readback)
                state=self.state()
                self.assertEqual(state['data']['drive_readback_status'],'BLOCKED')
                self.assertIn('consumer_marker_invalid',state['data']['g0_reasons'])
                self.assertFalse(state['authority']['research_allowed'])
                self.assertFalse(state['authority']['model_portfolio_allowed'])
                readback['consumer']='VERIFIED_SQL_RESEARCH_CACHE'
                self.put('drive_readback',readback)
        self.assertEqual(self.state()['data']['drive_readback_status'],'VERIFIED')

    def test_g0_run_identity_requires_canonical_positive_numeric_form(self):
        self.assertEqual(self.state()['data']['drive_readback_status'],'VERIFIED')
        for value in ('abc','history-x-1','history-1-x','history-0-1',
                      'history-1-0','history-1','',None):
            with self.subTest(value=value):
                code=self.payload('code');code['g0_run']['run_id']=value;self.put('code',code)
                catalog=self.payload('catalog');catalog['run_id']=value;self.put('catalog',catalog)
                commit=self.payload('commit');commit['run_id']=value;commit['catalog']=self.hash('catalog');self.put('commit',commit)
                ex=self.payload('execution');ex['run_id']=value
                ex.update(catalog_sha256=self.hash('catalog'),commit_sha256=self.hash('commit'));self.put('execution',ex)
                readback=self.payload('drive_readback')
                readback.update(catalog_sha256=self.hash('catalog'),commit_sha256=self.hash('commit'),
                                execution_receipt_sha256=self.hash('execution'))
                self.put('drive_readback',readback)
                state=self.state()
                self.assertEqual(state['data']['g0_status'],'BLOCKED')
                self.assertIn('execution_identity_mismatch',state['data']['g0_reasons'])
                self.assertFalse(state['authority']['research_allowed'])

    def test_invalid_expiry_chronology_blocks_before_stale(self):
        ref=self.manifest['sources']['quality'][0]
        ref['collected_at']=self.at(-5)
        ref['expires_at']=self.at(-6)
        state=self.state()
        self.assertEqual(state['source_status']['quality']['status'],'BLOCKED')
        self.assertEqual(state['source_status']['quality']['reason'],'source_expiry_conflict')
        self.assertEqual(state['data']['g0_status'],'BLOCKED')

    def test_hash_mismatch_revokes_readback_and_research(self):
        (self.root/'catalog.json').write_text('{}')
        state=self.state();self.assertEqual(state['data']['g0_status'],'BLOCKED')
        self.assertNotEqual(state['data']['drive_readback_status'],'VERIFIED')
        self.assertFalse(state['authority']['research_allowed'])

    def test_source_expiry_invalidates_prior_state(self):
        old=self.state();self.manifest['sources']['quality'][0]['expires_at']=self.at(-2)
        self.assertEqual(self.state()['data']['g0_status'],'STALE')
        with self.assertRaises(b.ContractError):m.verify_state(old,self.manifest,self.root,self.now,self.sha)

    def test_stale_book_cannot_remain_verified(self):
        self.put('actual_broker',dict(status='VERIFIED'))
        self.manifest['sources']['actual_broker'][0]['expires_at']=self.at(-2)
        self.assertEqual(self.state()['books']['actual_broker']['status'],'STALE')

    def test_missing_source_does_not_fallback_to_old_success(self):
        self.manifest['sources'].pop('execution')
        state=self.state();self.assertEqual(state['data']['g0_status'],'UNKNOWN')
        self.assertFalse(state['authority']['research_allowed'])

    def test_intake_must_be_fresh_and_cannot_be_self_supplied_state(self):
        self.manifest['expires_at']=self.at(-2)
        with self.assertRaises(b.ContractError):self.state()
        with self.assertRaisesRegex(b.ContractError,'current_canonical_inputs_required'):
            b.build_tasks({},self.root,b.contracts(),self.now,self.sha,self.config)

    def test_public_board_requires_materialized_state(self):
        state=self.state()
        tasks=b.build_tasks(state,self.root,b.contracts(),self.now,self.sha,self.config,
            canonical_inputs=self.manifest,evidence_root=self.root)
        self.assertEqual(tasks,[])
        state.pop('materialization')
        with self.assertRaisesRegex(b.ContractError,'state_not_materialized'):
            b.build_tasks(state,self.root,b.contracts(),self.now,self.sha,self.config,
                canonical_inputs=self.manifest,evidence_root=self.root)

    def test_tampering_and_old_code_fail_closed(self):
        state=self.state();state['authority']['selector_allowed']=True
        with self.assertRaises(b.ContractError):m.verify_state(state,self.manifest,self.root,self.now,self.sha)
        with self.assertRaises(b.ContractError):m.verify_state(self.state(),self.manifest,self.root,self.now,'b'*40)

    def test_inputs_unchanged_and_all_economic_authority_false(self):
        before={p.name:b.file_hash(p) for p in self.root.iterdir()}
        state=self.state()
        self.assertEqual(before,{p.name:b.file_hash(p) for p in self.root.iterdir()})
        for key in ('account_rebalance_allowed','target_mutation_allowed','paper_mutation_allowed',
                    'broker_mutation_allowed','fullrun_allowed','production_activation_allowed'):
            self.assertFalse(state['authority'][key])

    def test_traversal_and_future_metadata_block(self):
        self.manifest['sources']['quality'][0]['path']='../quality.json'
        self.assertEqual(self.state()['data']['g0_status'],'BLOCKED')
        self.manifest['sources']['code'][0]['collected_at']=self.at(5)
        self.assertFalse(self.state()['authority']['research_allowed'])

    def test_public_a0_skip_reuse_is_invalidated_by_data_identity(self):
        from control_plane_agent_contract_smoke import ControlPlaneTests
        fixture=ControlPlaneTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.root=self.root;fixture.now=self.now;fixture.sha=self.sha;fixture.config=self.config
        fixture.state=self.state()
        fixture.add_request('A1')
        self.manifest['requests']=fixture.state['requests']
        fixture.state=self.state()
        fixture.complete()
        self.manifest['completed_tasks']=fixture.state['completed_tasks']
        ready=self.state()
        tasks=b.build_tasks(ready,self.root,b.contracts(),self.now,self.sha,self.config,
            canonical_inputs=self.manifest,evidence_root=self.root)
        self.assertEqual(tasks[0]['status'],'SKIP_UNCHANGED')
        old_key=tasks[0]['task_key']
        # Different hash-bound execution identity, same otherwise valid raw data.
        self.manifest['sources']['execution'][0]['identity']='fixture:new-durable-execution-observation'
        changed=self.state()
        tasks=b.build_tasks(changed,self.root,b.contracts(),self.now,self.sha,self.config,
            canonical_inputs=self.manifest,evidence_root=self.root)
        self.assertNotEqual(tasks[0]['task_key'],old_key)
        self.assertNotEqual(tasks[0]['status'],'SKIP_UNCHANGED')

    def test_malformed_nested_github_run_is_explicitly_blocked(self):
        for value in (None, [], 'failure'):
            with self.subTest(value=value):
                code=self.payload('code');code['g0_run']=value;self.put('code',code)
                state=self.state()
                self.assertEqual(state['data']['g0_status'],'BLOCKED')
                self.assertEqual(state['source_status']['code']['status'],'BLOCKED')
                self.assertFalse(state['authority']['research_allowed'])

    def test_readback_must_match_execution(self):
        readback=self.payload('drive_readback');readback['execution_receipt_sha256']='f'*64
        self.put('drive_readback',readback)
        self.assertEqual(self.state()['data']['drive_readback_status'],'BLOCKED')

    def test_missing_or_invalid_g0_code_binding_blocks_research(self):
        for value in (None, '', 'bad', 'a'*39, 123):
            with self.subTest(value=value):
                code=self.payload('code');code['g0_run']['head_sha']=value;self.put('code',code)
                catalog=self.payload('catalog');catalog['code_sha']=value;self.put('catalog',catalog)
                commit=self.payload('commit');commit['catalog']=self.hash('catalog');self.put('commit',commit)
                ex=self.payload('execution');ex.update(catalog_sha256=self.hash('catalog'),commit_sha256=self.hash('commit'));self.put('execution',ex)
                readback=self.payload('drive_readback');readback.update(catalog_sha256=self.hash('catalog'),commit_sha256=self.hash('commit'),execution_receipt_sha256=self.hash('execution'));self.put('drive_readback',readback)
                state=self.state()
                self.assertEqual(state['data']['g0_status'],'BLOCKED')
                self.assertIn('github_run_code_missing_or_invalid',state['data']['g0_reasons'])
                self.assertFalse(state['authority']['research_allowed'])
                self.assertFalse(state['authority']['model_portfolio_allowed'])

    def test_cli_preserves_stale_intake_reason(self):
        state_path=self.root/'state.json';state_path.write_text(json.dumps(self.state()))
        self.manifest.update(observed_at=self.at(-120),expires_at=self.at(-90))
        intake=self.root/'intake.json';intake.write_text(json.dumps(self.manifest))
        out=self.root/'board'
        result=subprocess.run([sys.executable,str(ROOT/'tools/run_agent_board.py'),
            '--latest-run',str(self.root),'--system-state',str(state_path),
            '--canonical-inputs',str(intake),'--evidence-root',str(self.root),
            '--output-dir',str(out)],capture_output=True,text=True)
        self.assertEqual(result.returncode,2,result.stderr)
        self.assertEqual(json.loads((out/'board_summary.json').read_text())['blockers'],['intake_stale_or_future'])


def main():
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(StateTests))
    return 0 if result.wasSuccessful() else 1

if __name__=='__main__':raise SystemExit(main())
