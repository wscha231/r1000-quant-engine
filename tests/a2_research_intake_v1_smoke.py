"""Synthetic supplied-byte H1 controls; no actual source/admission evidence."""
from __future__ import annotations
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'research'))
sys.path.insert(0, str(ROOT / 'tests'))
import a2_research_intake_v1 as h

CUTOFF = '2026-10-15T00:00:00Z'
T = '2026-10-13T00:00:00Z'
PILLAR = 'earnings_revision_operating_acceleration'

def identities(n=1):
    return h.canonical({'scope':'SUPPLIED_US_IDENTITY_ASSERTIONS','rows':[
        {'security_id':f'US:S{i}','issuer_id':f'CIK:{i}','tickers':[f'S{i}',f'OLD{i}'],'country':'US','currency':'USD'} for i in range(n)]})

def inventory():
    result={}
    for name,sha in h.SCHEMAS.values():
        raw=(ROOT/'research/control_plane'/name).read_bytes()
        if h.digest(raw)!=sha:
            # Test corpus conversion only, never runtime source normalization.
            lf=raw.replace(b'\r\n',b'\n')
            if h.digest(lf)!=sha: raise ValueError('schema_fixture_git_lf_hash')
            raw=lf
        result['SCHEMA:'+name]=raw
    return result

def event(i=0, **kw):
    out=dict(event_id=f'E:{i}',cohort_id=f'C:{i}',event_family='EARNINGS',observed_at=T,published_at=T,
        available_at=T,collected_at=T,expires_at='2026-10-20T00:00:00Z',source_graph_artifact_id=None,
        source_graph_sha256=None,primary_source='TELEGRAM_SECONDARY',verification_level='V0',claim='Synthetic discovery only',
        verified_fact=None,issuer_ids=[f'CIK:{i}'],security_ids=[f'US:S{i}'],tickers=[f'S{i}'],asset_ids=[f'US:S{i}'],
        themes=['T0'],industry_ids=[],underlyings=[],transmission_channel='DEMAND',affected_pillars=[PILLAR],horizon='1M',
        materiality='LOW',invalidation='Recheck source',state='DISCOVERED',assessment_eligible=False,
        score_contribution=0,requires_a3_refresh=False,authority=h.closed())
    out.update(kw); return out

def envelope(events):
    return dict(schema_version='a2-event-handoff-v1',as_of=CUTOFF,events=events,research_only=True,authority=h.closed())

def graph_event():
    import a3_candidate_packet_v1_smoke as fixtures
    fixtures.RAW.clear()
    graph=fixtures.graph(); graph['asset_id']='US:S0'; graph['issuer_id']='CIK:0'
    memory=inventory()
    for (aid,sha),raw in fixtures.RAW.items(): memory[aid]=raw
    memory['GRAPH']=h.canonical(graph)
    row=event(verification_level='V2',primary_source='COMPANY_IR',state='TRACK',assessment_eligible=True,
              verified_fact='Supplied graph internally consistent',source_graph_artifact_id='GRAPH',source_graph_sha256=h.digest(memory['GRAPH']))
    return row,graph,memory

def queue():
    reason=dict(security_id='US:S0',ticker='S0',reason_type='REVIEWED_THEME_RESEARCH',source_kind='THEME',polarity='CANDIDATE',
        status='ACTIVE',first_seen_at=T,last_observed_at=T,valid_until='',source_event_id='THEME:1',source_hash='a'*64,
        source_quality='BUSINESS_REVIEW_PINNED_EVALUATION_PENDING',security_type='EQUITY',notes='theme_id=T0')
    item=dict(asset_id='US:S0',identity_kind='LISTED_SECURITY',security_id='US:S0',issuer_id='CIK:0',ticker='S0',state='DATA_PENDING',
        membership_reasons=[reason],required_channels=['price'],channel_status={'price':'CONSUMER_RECEIPT_MISSING'},
        next_action='VERIFY_INPUTS',first_seen_at=T,last_checked_at=T,authority=h.closed())
    return dict(schema_version='candidate-data-queue-v1',as_of=CUTOFF,research_only=True,direct_score_contribution=0,authority=h.closed(),items=[item])

def delta():
    return dict(security_id='US:S0',issuer_id='CIK:0',fingerprints={k:'a'*64 for k in h.FINGERPRINTS},
        expires_at='2026-10-20T00:00:00Z',exceptions={k:False for k in h.EXCEPTIONS},research_reuse_ready=True,affected_pillars=[PILLAR])

def reference(aid,raw):
    return dict(artifact_id=aid,sha256=h.digest(raw),available_at=T,collected_at=T,expires_at='2026-10-20T00:00:00Z')

def cohort(matured=False):
    sessions=('2025-09-02','2025-09-08','2025-09-15','2025-10-01','2025-12-01','2026-03-02','2026-09-01')
    targets={f'D:0:{horizon}':{'session':session,'close_at':session+'T21:00:00Z'} for horizon,session in zip(h.HORIZONS,sessions)}
    calendar=h.canonical({'schema':'h1-supplied-target-calendar-v1','targets':targets})
    rows=[]
    for horizon in h.HORIZONS:
        row=dict(event_id='E:0',session_clock='NYSE_CLOSE',target_calendar_sha256=h.digest(calendar),data_manifest_sha256='a'*64,
            config_sha256='b'*64,model_sha256='c'*64,model_id='MODEL:FIXTURE',code_sha256='d'*64,issuer_id='CIK:0',security_id='US:S0',asset_id='US:S0',
            decision_id='D:0',cohort_id='C:0',benchmark_id='US:SPY',decision_at='2025-09-01T21:00:00Z',horizon=horizon,target_session=targets['D:0:'+horizon]['session'],
            status='MATURED' if matured else 'UNRESOLVED',selection_status='WATCH',asset_return=0.1 if matured else None,
            benchmark_return=0.05 if matured else None,excess_return=0.05 if matured else None,source_sha256=None,
            outcome_session=targets['D:0:'+horizon]['session'] if matured else None,outcome_available_at=targets['D:0:'+horizon]['close_at'] if matured else None,
            include_in_denominator=True,authority=h.closed())
        rows.append(row)
    excluded={'source_sha256','status','selection_status','authority','include_in_denominator'}
    # selection_status remains part of the immutable outcome binding.
    excluded.remove('selection_status')
    outcomes=h.canonical({'schema':'h1-supplied-outcomes-v1','rows':[{k:v for k,v in row.items() if k not in excluded} for row in rows]})
    if matured:
        for row in rows: row['source_sha256']=h.digest(outcomes)
    data=dict(schema_version='matured-outcome-cohort-v1',generated_at=CUTOFF,rows=rows,coverage_status='COMPLETE_EXACT' if matured else 'INCOMPLETE',
        learning_eligible=False,research_only=True,authority=h.closed(),calendar_ref=reference('CAL',calendar),outcome_ref=reference('OUT',outcomes) if matured else None)
    memory=inventory(); memory.update(CAL=calendar,OUT=outcomes)
    return data,memory

class IntakeTests(unittest.TestCase):
    def test_private_maturity_replays_a_frozen_kernel_and_decision_manifest(self):
        from tools import run_a2_research_intake as cli

        frozen, artifacts = cohort(False)
        kernel = b'def predict(features):\n    return features\n'
        base_commit = 'a' * 40
        manifest = h.canonical({'base': base_commit, 'source': 'fixture'})
        for row in frozen['rows']:
            row.update(code_sha256=h.digest(kernel), data_manifest_sha256=h.digest(manifest))
        receipt = self.check_cohort(frozen, artifacts)
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)

            def file(name, raw):
                (root / name).write_bytes(raw)
                return {'path': name, 'sha256': h.digest(raw)}

            document = dict(cohort=file('frozen', h.canonical(frozen)), outcomes=None)
            request = dict(schema='a8-maturity-files-v1', frozen=document,
                           previous=document, current=document,
                           previous_response=file('response', h.canonical(receipt)),
                           calendar=file('calendar', artifacts['CAL']),
                           identities=file('identities', identities()),
                           expires_at='2026-10-16T00:00:00Z')
            descriptor = dict(schema='a8-kernel-implementation-v1', base_commit=base_commit,
                              kernel=file('kernel', kernel),
                              decision_manifest=file('manifest', manifest))

            def run(implementation):
                ref = file('implementation', h.canonical(implementation))
                query = file('request', h.canonical(dict(request, implementation=ref)))
                return cli.prepare(input_root=root, request_path=query['path'],
                                   request_sha256=query['sha256'], cutoff=CUTOFF, maturity_only=True)

            result = run(descriptor)
            self.assertEqual(result['status'], 'PENDING_VERIFIED_OUTCOMES')
            self.assertEqual((result['denominator_count'], result['changed_count']), (7, 0))
            self.assertFalse(result['learning_eligible'])
            self.assertIsNone(result['proposal'])

            with self.assertRaisesRegex(cli.intake.IntakeError, 'MATURITY_KERNEL_BASE_COMMIT'):
                run(dict(descriptor, base_commit='b' * 40))
            other_manifest = file('wrong-manifest', h.canonical({'base': base_commit}))
            with self.assertRaisesRegex(cli.intake.IntakeError, 'MATURITY_DECISION_MANIFEST_HASH'):
                run(dict(descriptor, decision_manifest=other_manifest))
            other_kernel = file('wrong-kernel', kernel + b'\n')
            with self.assertRaisesRegex(cli.intake.IntakeError, 'MATURITY_IMPLEMENTATION_HASH'):
                run(dict(descriptor, kernel=other_kernel))
            (root / 'kernel').write_bytes(kernel + b'\n')
            with self.assertRaisesRegex(cli.intake.IntakeError, 'FILE_HASH_MISMATCH'):
                run(descriptor)

    def test_private_maturity_routes_only_new_or_corrected_rows(self):
        from tools import run_a2_research_intake as cli

        frozen, frozen_memory = cohort(False)
        all_matured, full_memory = cohort(True)
        implementation = h.canonical({'base_commit': 'a' * 40})
        for row in frozen['rows'] + all_matured['rows']:
            row['code_sha256'] = h.digest(implementation)
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)

            def file(name, raw):
                (root / name).write_bytes(raw)
                return {'path': name, 'sha256': h.digest(raw)}

            def stage(name, count, correction=False):
                doc = copy.deepcopy(frozen)
                memory = dict(frozen_memory)
                measured = copy.deepcopy(h.decode(full_memory['OUT'])['rows'][:count])
                for index, item in enumerate(measured):
                    row = copy.deepcopy(all_matured['rows'][index])
                    item['code_sha256'] = row['code_sha256']
                    if correction and index == 0:
                        item['asset_return'] = row['asset_return'] = 0.12
                        item['excess_return'] = row['excess_return'] = 0.07
                    doc['rows'][index] = row
                source = None
                if measured:
                    raw = h.canonical({'schema': 'h1-supplied-outcomes-v1', 'rows': measured})
                    source = file(name + '-outcomes', raw)
                    doc['outcome_ref'] = reference('OUT', raw)
                    memory['OUT'] = raw
                    for row in doc['rows'][:count]:
                        row['source_sha256'] = h.digest(raw)
                receipt = self.check_cohort(doc, memory)
                return dict(cohort=file(name, h.canonical(doc)), outcomes=source), file(name + '-response', h.canonical(receipt))

            base, baseline = stage('frozen', 0)
            one, one_receipt = stage('one', 1)
            two, two_receipt = stage('two', 2)
            corrected, _ = stage('corrected', 2, correction=True)
            common = dict(schema='a8-maturity-files-v1', frozen=base,
                          calendar=file('calendar', frozen_memory['CAL']),
                          identities=file('identities', identities()),
                          implementation=file('implementation', implementation),
                          expires_at='2026-10-16T00:00:00Z')

            def run(old, receipt, current):
                request = file('request', h.canonical(dict(common, previous=old,
                               previous_response=receipt, current=current)))
                return cli.prepare(input_root=root, request_path=request['path'],
                                   request_sha256=request['sha256'], cutoff=CUTOFF, maturity_only=True)

            first = run(base, baseline, one)
            self.assertEqual((first['denominator_count'], first['changed_count'], first['due_unmeasured_count']), (7, 1, 6))
            self.assertEqual(set(first['a0_parameters']), {'A8'})
            self.assertFalse(first['learning_eligible'])
            self.assertFalse(first['proposal']['execute'])
            appended = run(one, one_receipt, two)
            self.assertEqual((appended['changed_count'], appended['unchanged_count']), (1, 1))
            self.assertEqual(run(two, two_receipt, corrected)['changed_count'], 1)
            repeated = run(two, two_receipt, two)
            self.assertEqual(repeated['changed_count'], 0)
            self.assertIsNone(repeated['proposal'])
            self.assertEqual(repeated['a0_parameters'], {})
            self.assertEqual(repeated['status'], 'PENDING_VERIFIED_OUTCOMES')
            output = root / 'private-proposal'
            self.assertTrue(cli.write_maturity_result(output, first)['result_written'])
            reused = cli.write_maturity_result(output, first)
            self.assertEqual(reused['status'], 'REUSED_IDENTICAL_RESEARCH_PROPOSAL')
            self.assertFalse(reused['result_written'])
            self.assertEqual(reused['proposal_events_written'], 0)
            empty_path = root / 'unused'
            self.assertFalse(cli.write_maturity_result(empty_path, repeated)['result_written'])
            self.assertFalse(empty_path.exists())
            with self.assertRaisesRegex(cli.intake.IntakeError, 'FILE_HASH_MISMATCH'):
                cli.write_maturity_result(output, appended)

            with self.assertRaisesRegex(cli.intake.IntakeError, 'MATURITY_PREVIOUS_RECEIPT'):
                run(two, baseline, two)
            with self.assertRaisesRegex(cli.intake.IntakeError, 'MATURITY_PREVIOUS_OUTCOME_WITHDRAWN'):
                run(two, two_receipt, one)
            common['expires_at'] = CUTOFF
            with self.assertRaisesRegex(cli.intake.IntakeError, 'MATURITY_ROUTE_EXPIRED'):
                run(two, two_receipt, two)

    def check_events(self, events, memory=None, n=1):
        return h.validate_events(h.canonical(envelope(events)),cutoff=CUTOFF,artifact_resolver=h.MemoryArtifacts(memory or inventory()),identities=identities(n))

    def rejects(self, callable, *args, **kwargs):
        with self.assertRaises(h.IntakeError): callable(*args,**kwargs)

    def check_queue(self,value):
        return h.validate_queue(h.canonical(value),cutoff=CUTOFF,artifact_resolver=h.MemoryArtifacts(inventory()),identities=identities(2))

    def check_cohort(self,value,memory):
        return h.validate_cohort(h.canonical(value),cutoff=CUTOFF,artifact_resolver=h.MemoryArtifacts(memory),identities=identities())

    def test_P01_discovery_and_queue(self):
        result=self.check_events([event()]); self.assertEqual(result['events'][0]['graph_status'],'DISCOVERY_ONLY')
        self.assertFalse(result['canonical_verified']); self.assertFalse(result['events'][0]['assessment_eligible'])
        self.assertEqual(self.check_queue(queue())['items'][0]['state'],'DATA_PENDING')

    def test_P02_graph_research_without_authority(self):
        row,graph,memory=graph_event(); result=self.check_events([row],memory)
        self.assertEqual(result['events'][0]['graph_status'],'GRAPH_BYTES_CONSISTENT_REVIEW_UNAUTHENTICATED')
        self.assertFalse(result['events'][0]['assessment_eligible']); self.assertFalse(result['A5_eligible_input'])

    def test_P03_duplicate_keys_every_depth(self):
        for raw in (b'{"x":1,"x":2}',b'{"x":{"a":0,"a":1}}',b'{"x":[{"a":0,"a":1}]}'):
            self.rejects(h.decode,raw)
        raw=h.canonical(envelope([event()])).replace(b'"paper":false',b'"paper":false,"paper":true')
        self.rejects(h.validate_events,raw,cutoff=CUTOFF,artifact_resolver=h.MemoryArtifacts(inventory()),identities=identities())

    def test_P04_unknown_fields_all_boundaries(self):
        e=event(extra=0); self.rejects(self.check_events,[e])
        e=event(); e['authority']['new_flag']=False; self.rejects(self.check_events,[e])
        q=queue(); q['items'][0]['membership_reasons'][0]['extra']=0; self.rejects(self.check_queue,q)
        q=queue(); q['extra']=0; self.rejects(self.check_queue,q)
        c,m=cohort(); c['rows'][0]['extra']=0; self.rejects(self.check_cohort,c,m)
        c,m=cohort(); c['calendar_ref']['extra']=0; self.rejects(self.check_cohort,c,m)
        row,graph,memory=graph_event(); graph['sources'][0]['extra']=0; memory['GRAPH']=h.canonical(graph)
        row['source_graph_sha256']=h.digest(memory['GRAPH']); self.rejects(self.check_events,[row],memory)
        value,ref,memory=self.er_fixture(); ref['extra']=0; self.rejects(self.check_er,ref,memory)
        now=delta(); now['exceptions']['extra']=False
        self.rejects(h.plan_delta,h.canonical(delta()),h.canonical(now),cutoff=CUTOFF)

    def test_P05_strict_numbers_and_booleans(self):
        for raw in (b'{"x":NaN}',b'{"x":Infinity}',b'{"x":1e999}'):
            self.rejects(h.decode,raw)
        for bad in (True,'0',None): self.rejects(self.check_events,[event(score_contribution=bad)])
        for bad in (0,1): self.rejects(self.check_events,[event(assessment_eligible=bad)])

    def test_P06_preallocation_bounds(self):
        raw=b'{"x":"[\\\"{}]"}'
        with patch.object(h,'MAX_BYTES',len(raw)): self.assertEqual(h.decode(raw)['x'],'["{}]')
        with patch.object(h,'MAX_BYTES',len(raw)-1): self.rejects(h.decode,raw)
        with patch.object(h,'MAX_DEPTH',2):
            self.assertEqual(h.decode(b'{"x":{}}'),{'x':{}}); self.rejects(h.decode,b'{"x":{"y":{}}}')
        with patch.object(h,'MAX_TOKENS',3):
            self.assertEqual(h.decode(b'{"x":0}'),{'x':0}); self.rejects(h.decode,b'{"x":0,"y":1}')
        with patch.object(h,'MAX_TOTAL_BYTES',2):
            h.MemoryArtifacts({'A':b'{}'}); self.rejects(h.MemoryArtifacts,{'A':b'{}','B':b'1'})
        self.rejects(h.MemoryArtifacts,lambda aid,sha:b'{}')
        self.assertEqual(h.decode(b'{"x":[0,1,2]}',max_entries=3)['x'],[0,1,2])
        with patch.object(h.json,'loads',side_effect=RuntimeError('tree allocation forbidden')):
            self.rejects(h.decode,b'{"x":[0,1,2,3]}',max_entries=3)
        self.assertEqual(len(h.decode(h.canonical({'rows':[0]*1001}),max_entries=10000)['rows']),1001)
        self.rejects(h.decode,h.canonical({'rows':[0]*1001}))

    def test_P07_future_available(self):
        self.rejects(self.check_events,[event(available_at='2026-10-16T00:00:00Z')])

    def test_P08_future_collected(self):
        self.rejects(self.check_events,[event(collected_at='2026-10-16T00:00:00Z')])

    def test_P09_clock_order_observation_expiry(self):
        for kw in ({'published_at':'2026-10-14T00:00:00Z'}, {'available_at':'2026-10-14T00:00:00Z'},
                   {'observed_at':'2026-10-16T00:00:00Z'},{'published_at':'2026-10-13T00:00:00'}, {'expires_at':'2026-10-12T00:00:00Z'}):
            self.rejects(self.check_events,[event(**kw)])

    def test_P10_identity_no_ticker_inference(self):
        for kw in ({'issuer_ids':['WRONG']},{'security_ids':['UNKNOWN']},{'tickers':['UNKNOWN']},{'asset_ids':['WRONG']}):
            self.rejects(self.check_events,[event(**kw)])

    def test_P11_V0_no_verification(self):
        for kw in ({'assessment_eligible':True},{'score_contribution':1},{'verified_fact':'claimed'},{'state':'TRACK'},{'state':'VERIFIED'}):
            self.rejects(self.check_events,[event(**kw)])

    def test_P12_telegram_relabel(self):
        row,graph,memory=graph_event(); row['primary_source']='TELEGRAM_SECONDARY'
        self.rejects(self.check_events,[row],memory)

    def test_P13_graph_raw_and_unknown_conflicts(self):
        row,graph,memory=graph_event(); memory['GRAPH']+=b' '; self.rejects(self.check_events,[row],memory)
        row,graph,memory=graph_event(); memory['RAW:IR']=b'tampered'; self.rejects(self.check_events,[row],memory)
        row,graph,memory=graph_event(); graph['sources'][1]['raw_artifact_id']='RAW:IR'; memory['GRAPH']=h.canonical(graph)
        row['source_graph_sha256']=h.digest(memory['GRAPH']); self.rejects(self.check_events,[row],memory)
        for field in ('source_type','raw_sha256','independence_group','source_affiliation','supports_pillars'):
            row,graph,memory=graph_event(); graph['sources'][0][field]=[['bad']]
            memory['GRAPH']=h.canonical(graph); row['source_graph_sha256']=h.digest(memory['GRAPH'])
            self.rejects(self.check_events,[row],memory)

    def test_P14_graph_required_not_canonical(self):
        for tier in ('V1','V2'):
            self.rejects(self.check_events,[event(primary_source='IR',verification_level=tier)])
        row,graph,memory=graph_event(); row['state']='VERIFIED'; self.rejects(self.check_events,[row],memory)

    def test_P15_mirror_independence(self):
        for field,bad in (('independence_group','ISSUER:EXAMPLE'),('raw_sha256',None),('source_type','COMPANY_IR')):
            row,graph,memory=graph_event()
            if field=='raw_sha256':
                graph['sources'][1]['raw_artifact_id']=graph['sources'][0]['raw_artifact_id']; bad=graph['sources'][0]['raw_sha256']
            graph['sources'][1][field]=bad
            if field=='source_type': graph['sources'][1]['source_affiliation']='ISSUER'
            memory['GRAPH']=h.canonical(graph); row['source_graph_sha256']=h.digest(memory['GRAPH'])
            self.rejects(self.check_events,[row],memory)

    def test_P16_inclusive_anchor_and_midnight(self):
        rows=[]
        for index,t in enumerate(('2026-10-12T23:00:00Z','2026-10-13T22:00:00Z','2026-10-13T23:00:00Z')):
            rows.append(event(event_id=f'E:{index}',published_at=t,available_at=t,collected_at=t,observed_at=t))
        self.assertEqual(len(self.check_events(rows)['clusters']),1)

    def test_P17_no_chain_family_or_security_merge(self):
        rows=[event(event_id='E:A'),event(event_id='E:B',published_at='2026-10-14T00:00:00Z',available_at='2026-10-14T00:00:00Z',collected_at='2026-10-14T00:00:00Z'),
              event(event_id='E:C',published_at='2026-10-14T00:00:01Z',available_at='2026-10-14T00:00:01Z',collected_at='2026-10-14T00:00:01Z'),
              event(event_id='E:D',event_family='GUIDANCE'),event(1)]
        self.assertEqual(len(self.check_events(rows,n=2)['clusters']),4)

    def test_P18_deterministic_tie_and_ticker_rename(self):
        a,b=event(event_id='E:A'),event(event_id='E:B',tickers=['OLD0'])
        one=self.check_events([b,a]); two=self.check_events([a,b])
        self.assertEqual(one['clusters'],two['clusters']); self.assertEqual(one['active_security_count'],1)

    def test_P19_active_security_cap(self):
        self.assertEqual(self.check_events([event(i) for i in range(30)],n=31)['active_security_count'],30)
        self.rejects(self.check_events,[event(i) for i in range(31)],n=31)

    def test_P20_active_theme_cap(self):
        self.assertEqual(self.check_events([event(themes=[f'T{i}' for i in range(10)])])['active_theme_count'],10)
        self.rejects(self.check_events,[event(themes=[f'T{i}' for i in range(11)])])

    def test_P21_expired_denominator_retained(self):
        result=self.check_events([event(i,expires_at=CUTOFF) for i in range(31)],n=31)
        self.assertEqual(result['active_security_count'],0); self.assertEqual(len(result['events']),31)
        self.assertTrue(all(e['include_in_denominator'] for e in result['events']))

    def test_P22_unique_security_queue(self):
        q=queue(); q['items'].append(copy.deepcopy(q['items'][0])); self.rejects(self.check_queue,q)
        q=queue(); second=copy.deepcopy(q['items'][0]); second.update(asset_id='US:S1',security_id='US:S1',ticker='S1')
        second['membership_reasons'][0].update(security_id='US:S1',ticker='S1'); q['items'].append(second)
        ids=json.loads(identities(2)); ids['rows'][1]['issuer_id']='CIK:0'
        result=h.validate_queue(h.canonical(q),cutoff=CUTOFF,artifact_resolver=h.MemoryArtifacts(inventory()),identities=h.canonical(ids))
        self.assertEqual(len(result['items']),2)

    def test_P23_unknown_prior_reconcile(self):
        result=h.reference_preview(b'{"entries":null}',cutoff=CUTOFF,artifact_resolver=h.MemoryArtifacts(inventory()))
        self.assertEqual(result['reference_status'],'RECONCILE_PENDING')
        self.assertEqual(h.plan_delta(None,h.canonical(delta()),cutoff=CUTOFF)['plan'],'RECONCILE_PENDING')

    def test_P24_skip_planning_only(self):
        raw=h.canonical(delta()); result=h.plan_delta(raw,raw,cutoff=CUTOFF)
        self.assertEqual(result['plan'],'SKIP_UNCHANGED'); self.assertFalse(result['execution_permitted'])

    def test_P25_same_hash_exceptions(self):
        prior=delta()
        for exception in h.EXCEPTIONS:
            now=copy.deepcopy(prior); now['exceptions'][exception]=True
            self.assertEqual(h.plan_delta(h.canonical(prior),h.canonical(now),cutoff=CUTOFF)['plan'],'REFRESH_REQUIRED')
        now=delta(); now['expires_at']=CUTOFF
        self.assertEqual(h.plan_delta(h.canonical(prior),h.canonical(now),cutoff=CUTOFF)['plan'],'REFRESH_REQUIRED')
        now=delta(); now['expires_at']='2026-10-21T00:00:00Z'
        self.assertEqual(h.plan_delta(h.canonical(prior),h.canonical(now),cutoff=CUTOFF)['plan'],'REFRESH_REQUIRED')
        now=delta(); now['affected_pillars']=[['bad']]
        self.rejects(h.plan_delta,h.canonical(prior),h.canonical(now),cutoff=CUTOFF)

    def test_P26_price_and_earnings(self):
        for name,expected in (('market_price',{'market','valuation','ER'}),('earnings_consensus',{'earnings','valuation','ER'})):
            now=delta(); now['fingerprints'][name]='b'*64
            result=h.plan_delta(h.canonical(delta()),h.canonical(now),cutoff=CUTOFF)
            self.assertEqual(set(result['refresh']),expected)

    def test_P27_industry_and_regime(self):
        for name,expected in (('industry',{PILLAR}),('regime',{'downside','portfolio_overlay'})):
            now=delta(); now['fingerprints'][name]='b'*64
            self.assertEqual(set(h.plan_delta(h.canonical(delta()),h.canonical(now),cutoff=CUTOFF)['refresh']),expected)

    def test_P28_integrity_full_review(self):
        for name in ('source','accounting'):
            now=delta(); now['fingerprints'][name]='b'*64
            self.assertEqual(h.plan_delta(h.canonical(delta()),h.canonical(now),cutoff=CUTOFF)['plan'],'BLOCKED_FULL_A3_REVIEW')
        now=delta(); now['issuer_id']='CIK:OTHER'
        self.assertEqual(h.plan_delta(h.canonical(delta()),h.canonical(now),cutoff=CUTOFF)['plan'],'BLOCKED_FULL_A3_REVIEW')

    def er_fixture(self):
        import a3_candidate_packet_v1_smoke as fixtures
        value=fixtures.valid_er(); value.update(asset_id='US:S0',issuer_id='CIK:0')
        for horizon in ('1m','3m','6m','12m'): value['expected_return_'+horizon]=0
        raw=h.canonical(value); memory=inventory(); memory['ER']=raw
        return value,reference('ER',raw),memory

    def check_er(self,ref,memory):
        return h.er_preview(None if ref is None else h.canonical(ref),cutoff=CUTOFF,artifact_resolver=h.MemoryArtifacts(memory),security_id='US:S0',issuer_id='CIK:0',benchmark_id='US:SPY')

    def test_P29_missing_ER_distinct_from_declared_zero(self):
        self.assertIsNone(self.check_er(None,inventory())['validated_er'])
        value,ref,memory=self.er_fixture(); result=self.check_er(ref,memory)
        self.assertEqual(result['declared_er']['1m']['expected_return'],0); self.assertIsNone(result['validated_er'])

    def test_P30_ER_qualification(self):
        for key,bad in (('net_of_costs',False),('validation_status','SCENARIO'),('benchmark_id','US:QQQ'),('asset_id','WRONG'),('issuer_id','WRONG')):
            value,ref,memory=self.er_fixture(); value[key]=bad; memory['ER']=h.canonical(value); ref['sha256']=h.digest(memory['ER'])
            self.rejects(self.check_er,ref,memory)
        value,ref,memory=self.er_fixture(); ref['expires_at']=CUTOFF; self.rejects(self.check_er,ref,memory)

    def test_P31_authority_every_flag(self):
        for key in h.FLAGS:
            e=event(); e['authority'][key]=True; self.rejects(self.check_events,[e])
            q=queue(); q['authority'][key]=True; self.rejects(self.check_queue,q)
            c,m=cohort(); c['rows'][0]['authority'][key]=True; self.rejects(self.check_cohort,c,m)

    def test_P32_all_horizons_exact_candidates(self):
        c,m=cohort(True); result=self.check_cohort(c,m)
        self.assertTrue(result['maturity_candidate']); self.assertFalse(result['learning_eligible'])
        self.assertEqual({r['horizon'] for r in result['rows']},set(h.HORIZONS))

    def test_P33_late_immature_missing(self):
        for key,bad in (('outcome_session','2026-10-15'),('outcome_available_at','2026-10-16T00:00:00Z'),('asset_return',None)):
            c,m=cohort(True); c['rows'][0][key]=bad; self.rejects(self.check_cohort,c,m)
        c,m=cohort(); c['rows'][0]['asset_return']=0; self.rejects(self.check_cohort,c,m)
        c,m=cohort(True); c['rows'].pop(); self.rejects(self.check_cohort,c,m)
        c,m=cohort(True); c['rows'][0]['outcome_available_at']='2025-09-02T00:00:00Z'; self.rejects(self.check_cohort,c,m)
        c,m=cohort(); self.assertEqual(self.check_cohort(c,m)['denominator_count'],7)

    def test_P34_unselected_delisted_denominator(self):
        for status in ('WATCH','REJECT','BLOCKED','NOT_SELECTED','DELISTED','EXITED'):
            c,m=cohort()
            for row in c['rows']: row['selection_status']=status; row['status']='DELISTED_OR_EXITED_PENDING'
            result=self.check_cohort(c,m); self.assertEqual(result['denominator_count'],7)
            self.assertTrue(all(r['include_in_denominator'] for r in result['rows']))

    def test_P35_inputs_unchanged_success_and_failure(self):
        row,graph,memory=graph_event(); before=copy.deepcopy((row,memory)); self.check_events([row],memory)
        self.assertEqual((row,memory),before)
        row['assessment_eligible']=0; before=copy.deepcopy((row,memory)); self.rejects(self.check_events,[row],memory)
        self.assertEqual((row,memory),before)

    def test_P36_no_IO_or_callback(self):
        memory=h.MemoryArtifacts(inventory()); raw=h.canonical(envelope([event()])); ids=identities()
        import socket, subprocess
        with patch('builtins.open',side_effect=RuntimeError('IO forbidden')),patch.object(Path,'open',side_effect=RuntimeError('IO forbidden')),patch.object(socket,'socket',side_effect=RuntimeError('network forbidden')),patch.object(subprocess,'Popen',side_effect=RuntimeError('process forbidden')):
            self.assertEqual(h.validate_events(raw,cutoff=CUTOFF,artifact_resolver=memory,identities=ids)['status'],'VALID_RESEARCH_PROPOSAL')
        self.rejects(h.validate_events,raw,cutoff=CUTOFF,artifact_resolver=lambda aid,sha:b'{}',identities=ids)

    def test_P37_deterministic_output_digest(self):
        first=self.check_events([event()]); second=self.check_events([event()])
        self.assertEqual(h.digest(h.canonical(first)),h.digest(h.canonical(second)))

    def test_P38_existing_registry_adapter_empty(self):
        result=h.reference_preview(b'{"entries":[]}',cutoff=CUTOFF,artifact_resolver=h.MemoryArtifacts(inventory()))
        self.assertEqual(result['reference_index']['status'],'EMPTY_INPUT')
        self.assertFalse(result['reference_index']['economic_consumption_allowed'])

    def test_registry_timestamp_refusals_are_intake_errors(self):
        self.assertTrue(issubclass(h.registry.ReferenceIndexError, ValueError))
        raw=h.canonical(delta())
        for bad in ('malformed', '2026-10-15T00:00:00', None, 42, {}, []):
            for invoke in (lambda: h.stamp(bad),
                           lambda: h.plan_delta(raw, raw, cutoff=bad),
                           lambda: h.er_preview(None, cutoff=bad, artifact_resolver=h.MemoryArtifacts(inventory()),
                                                security_id='US:S0', issuer_id='CIK:0', benchmark_id='US:SPY')):
                with self.subTest(bad=bad), self.assertRaisesRegex(h.IntakeError, '^TIMESTAMP$'):
                    invoke()

    def test_receipt_missing_with_known_expiry_remains_data_pending(self):
        q=queue(); item=q['items'][0]
        item['membership_reasons'][0]['valid_until']='2026-10-20T00:00:00Z'
        item['required_channels'].append('fundamentals')
        item['channel_status']['fundamentals']='DATA_PENDING'
        self.assertEqual(self.check_queue(q)['items'][0]['state'], 'DATA_PENDING')
        for state in ('DISCOVERED', 'REJECTED', 'STALE', 'QUARANTINED', 'RISK_WATCH'):
            item['state']=state
            with self.subTest(state=state), self.assertRaisesRegex(h.IntakeError, '^MISSING_RECEIPT_PENDING$'):
                self.check_queue(q)

    def test_outcome_artifact_cannot_predate_its_contained_returns(self):
        for available in (T, '2026-10-14T00:00:00Z'):
            c,m=cohort(True); c['rows'][-1]['outcome_available_at']=available
            outcomes=h.decode(m['OUT']); outcomes['rows'][-1]['outcome_available_at']=available
            m['OUT']=h.canonical(outcomes); sha=h.digest(m['OUT'])
            c['outcome_ref']['sha256']=sha
            for row in c['rows']: row['source_sha256']=sha
            if available == T:
                result=self.check_cohort(c,m)
                self.assertTrue(result['maturity_candidate']); self.assertFalse(result['learning_eligible'])
                c['outcome_ref']['available_at']='2026-10-12T23:59:59Z'
            with self.subTest(available=available), self.assertRaisesRegex(h.IntakeError, '^OUTCOME_REFERENCE_CLOCK$'):
                self.check_cohort(c,m)

    def test_integer_numeric_range_refuses_without_rounding_exact_ints(self):
        exact=2**53+1
        self.assertEqual(h.decode(h.canonical({'value': exact}))['value'], exact)
        fixture=self.er_fixture()
        for huge in (10**400, -(10**400)):
            with self.subTest(huge_sign=huge > 0), self.assertRaisesRegex(h.IntakeError, '^FINITE_NUMBER$'):
                h.decode(h.canonical({'value': huge}))
            value,ref,memory=copy.deepcopy(fixture); value['expected_return_1m']=huge
            memory['ER']=h.canonical(value); ref['sha256']=h.digest(memory['ER'])
            self.rejects(self.check_er,ref,memory)
        c,m=cohort(True); c['rows'][0]['excess_return']=10**400
        outcomes=h.decode(m['OUT']); outcomes['rows'][0]['excess_return']=10**400
        m['OUT']=h.canonical(outcomes); sha=h.digest(m['OUT']); c['outcome_ref']['sha256']=sha
        for row in c['rows']: row['source_sha256']=sha
        self.rejects(self.check_cohort,c,m)

    def test_reason_observation_cannot_postdate_containing_check(self):
        for expiry in ('', '2026-10-20T00:00:00Z'):
            q=queue(); item=q['items'][0]; reason=item['membership_reasons'][0]
            reason['valid_until']=expiry; reason['last_observed_at']='2026-10-14T00:00:00Z'
            with self.subTest(expiry=expiry), self.assertRaisesRegex(h.IntakeError, '^REASON_CLOCK$'):
                self.check_queue(q)
            item['last_checked_at']=reason['last_observed_at']
            self.assertEqual(self.check_queue(q)['items'][0]['last_checked_at'], reason['last_observed_at'])

    def test_null_reference_preview_still_requires_valid_cutoff(self):
        memory=h.MemoryArtifacts(inventory())
        for bad in ('malformed', '2026-10-15T00:00:00', None, 42, {}, []):
            with self.subTest(bad=bad), self.assertRaisesRegex(h.IntakeError, '^TIMESTAMP$'):
                h.reference_preview(b'{"entries":null}',cutoff=bad,artifact_resolver=memory)
        result=h.reference_preview(b'{"entries":null}',cutoff=CUTOFF,artifact_resolver=memory)
        self.assertEqual(result['reference_status'], 'RECONCILE_PENDING')
        self.assertFalse(any(result['authority'].values()))

    def test_P40_proof_schema_bytes_refused(self):
        for name,sha in h.SCHEMAS.values():
            memory=inventory(); memory['SCHEMA:'+name]+=b' '
            if name.startswith('a2_'): self.rejects(self.check_events,[event()],memory)
            elif name.startswith('candidate_'):
                self.rejects(h.validate_queue,h.canonical(queue()),cutoff=CUTOFF,artifact_resolver=h.MemoryArtifacts(memory),identities=identities())
            else:
                c,m=cohort(); m['SCHEMA:'+name]+=b' '; self.rejects(self.check_cohort,c,m)
        from tools import manual_foundation as manual
        expected={'research/a2_research_intake_v1.py','tools/run_a2_research_intake.py',
                  'tests/a2_research_intake_v1_smoke.py'}
        self.assertLessEqual(expected,set(manual.A6_FIXED_PROOF_PROGRAMS))
        self.assertLessEqual({'research/control_plane/'+name for name,sha in h.SCHEMAS.values()},set(manual.A6_FIXED_PROOF_INPUTS))

    def file_intake_fixture(self, root, events=None):
        from tools import run_a2_research_intake as caller
        values = {'events.json': h.canonical(envelope([event()] if events is None else events)),
                  'identities.json': identities(), 'original.bin': b'Already-held original fixture; no retrieval.'}
        for name, raw in values.items(): (root/name).write_bytes(raw)
        ref = lambda name: dict(path=name, sha256=h.digest(values[name]))
        request = dict(schema='a2-file-intake-v1', events=ref('events.json'),
            identities=ref('identities.json'), artifacts=[dict(artifact_id='RAW', **ref('original.bin'))],
            event_sources={e['event_id']: ['RAW'] for e in ([event()] if events is None else events)})
        return caller, request

    def file_intake_prepare(self, root, caller, request):
        raw = h.canonical(request); (root/'request.json').write_bytes(raw)
        return caller.prepare(input_root=root, request_path='request.json',
                              request_sha256=h.digest(raw), cutoff=CUTOFF)

    def test_file_caller_preserves_existing_proposal_and_hash_bound_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); caller, request=self.file_intake_fixture(root)
            with patch('socket.socket', side_effect=RuntimeError('NETWORK_FORBIDDEN')):
                first=self.file_intake_prepare(root,caller,request)
                second=self.file_intake_prepare(root,caller,request)
            self.assertEqual(h.canonical(first),h.canonical(second))
            self.assertEqual(first['proposal'],self.check_events([event()]))
            self.assertEqual(first['event_source_bindings']['E:0'][0]['sha256'],h.digest((root/'original.bin').read_bytes()))
            self.assertFalse(first['recurring_pipeline_connected'])
            self.assertFalse(any(first['authority'].values()))
            self.assertEqual(first['source_authenticity'],'NOT_VERIFIED')

    def test_file_caller_refuses_unpinned_manifest_and_tampered_raw(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); caller,request=self.file_intake_fixture(root)
            raw=h.canonical(request); (root/'request.json').write_bytes(raw)
            with self.assertRaisesRegex(caller.intake.IntakeError,'^FILE_HASH_MISMATCH$'):
                caller.prepare(input_root=root,request_path='request.json',request_sha256='0'*64,cutoff=CUTOFF)
            (root/'original.bin').write_bytes(b'changed')
            with self.assertRaisesRegex(caller.intake.IntakeError,'^FILE_HASH_MISMATCH$'):
                self.file_intake_prepare(root,caller,request)

    def test_file_caller_requires_complete_event_source_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); caller,request=self.file_intake_fixture(root)
            for bad in ({}, {'E:0':['MISSING']}, {'E:0':[]}, {'E:0':['RAW','RAW']}, {'E:0':['RAW'],'EXTRA':['RAW']}):
                request['event_sources']=bad
                with self.subTest(bad=bad),self.assertRaises(caller.intake.IntakeError):
                    self.file_intake_prepare(root,caller,request)

    def test_file_caller_refuses_traversal_links_and_duplicate_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); caller,request=self.file_intake_fixture(root)
            for bad in ('../original.bin','/original.bin','a/../original.bin','a//b','C:/secret','https://example.com/raw'):
                changed=copy.deepcopy(request); changed['artifacts'][0]['path']=bad
                with self.subTest(bad=bad),self.assertRaisesRegex(caller.intake.IntakeError,'^FILE_PATH$'):
                    self.file_intake_prepare(root,caller,changed)
            changed=copy.deepcopy(request); changed['artifacts']*=2
            with self.assertRaisesRegex(caller.intake.IntakeError,'^FILE_ARTIFACT_ID$'):
                self.file_intake_prepare(root,caller,changed)
            changed=copy.deepcopy(request); changed['artifacts'][0]['artifact_id']='SCHEMA:untrusted'
            with self.assertRaisesRegex(caller.intake.IntakeError,'^FILE_ARTIFACT_ID$'):
                self.file_intake_prepare(root,caller,changed)
            try: (root/'linked.bin').symlink_to(root/'original.bin')
            except OSError: pass  # Windows may deny creating symlinks; portable cases above still run.
            else:
                changed=copy.deepcopy(request); changed['artifacts'][0]['path']='linked.bin'
                with self.assertRaisesRegex(caller.intake.IntakeError,'^FILE_LINK$'):
                    self.file_intake_prepare(root,caller,changed)

    def test_file_caller_bounds_files_before_allocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); caller,request=self.file_intake_fixture(root)
            with (root/'original.bin').open('wb') as stream: stream.truncate(caller.intake.MAX_BYTES+1)
            with self.assertRaisesRegex(caller.intake.IntakeError,'^FILE_BYTE_BUDGET$'):
                self.file_intake_prepare(root,caller,request)
            (root/'original.bin').write_bytes(b'Already-held original fixture; no retrieval.')
            raw=h.canonical(request)
            with patch.object(caller.intake,'MAX_TOTAL_BYTES',len(raw)+1):
                with self.assertRaisesRegex(caller.intake.IntakeError,'^FILE_TOTAL_BUDGET$'):
                    self.file_intake_prepare(root,caller,request)

    def test_file_caller_refuses_special_files_before_open(self):
        import os
        from tools import run_a2_research_intake as caller
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'directory').mkdir()
            names=['directory']
            if hasattr(os,'mkfifo'):
                os.mkfifo(root/'fifo'); names.append('fifo')
            files=caller.Files(root)
            with patch.object(caller.Path,'open',side_effect=RuntimeError('MUST_REFUSE_BEFORE_OPEN')):
                for name in names:
                    with self.subTest(name=name),self.assertRaisesRegex(caller.intake.IntakeError,'^FILE_REGULAR$'):
                        files.read(dict(path=name,sha256='0'*64),'fixture')

    def test_file_caller_keeps_api_missing_duplicate_and_clock_refusals(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for rows in ([event(published_at=None)],[event(),event()],[event(published_at='2026-10-16T00:00:00Z')]):
                caller,request=self.file_intake_fixture(root,rows)
                with self.subTest(rows=rows),self.assertRaises(caller.intake.IntakeError):
                    self.file_intake_prepare(root,caller,request)

    def test_file_caller_cli_never_overwrites_success_or_publishes_failed_input(self):
        import contextlib, io
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); caller,request=self.file_intake_fixture(root)
            raw=h.canonical(request); (root/'request.json').write_bytes(raw)
            output=root/'proposal.json'
            args=['--input-root',str(root),'--request','request.json','--request-sha256',h.digest(raw),
                  '--cutoff',CUTOFF,'--output',str(output)]
            with contextlib.redirect_stdout(io.StringIO()): self.assertEqual(caller.main(args),0)
            original=output.read_bytes()
            with contextlib.redirect_stdout(io.StringIO()),patch.object(caller,'prepare',side_effect=RuntimeError('NO_RECOMPUTE')):
                self.assertEqual(caller.main(args),2)
            self.assertEqual(output.read_bytes(),original)
            bad=copy.deepcopy(request); bad['events']['sha256']='0'*64
            raw=h.canonical(bad); (root/'request.json').write_bytes(raw)
            args[args.index('--request-sha256')+1]=h.digest(raw)
            args[args.index('--output')+1]=str(root/'failed.json')
            with contextlib.redirect_stdout(io.StringIO()): self.assertEqual(caller.main(args),2)
            self.assertFalse((root/'failed.json').exists())

    def test_file_caller_write_barrier_and_cleanup_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); caller,request=self.file_intake_fixture(root)
            result=self.file_intake_prepare(root,caller,request)
            output=root/'proposal.json'
            def fail_sync(fd):
                self.assertFalse(output.exists())
                raise OSError('synthetic fsync refusal')
            with patch.object(caller.os,'fsync',side_effect=fail_sync):
                with self.assertRaises(OSError): caller.write_result(output,result)
            self.assertFalse(output.exists()); self.assertEqual(list(root.glob('.a2-intake-*.tmp')),[])
            with patch.object(caller.os,'link',side_effect=OSError('synthetic final-name refusal')):
                with self.assertRaises(OSError): caller.write_result(output,result)
            self.assertFalse(output.exists()); self.assertEqual(list(root.glob('.a2-intake-*.tmp')),[])
            with patch.object(caller.Path,'unlink',side_effect=OSError('synthetic cleanup refusal')):
                summary=caller.write_result(output,result)
            self.assertEqual(summary['status'],'READ_ONLY_RESEARCH_PROPOSAL')
            self.assertFalse(summary['temporary_cleanup_complete'])
            self.assertEqual(output.read_bytes(),h.canonical(result))
            for abandoned in root.glob('.a2-intake-*.tmp'): abandoned.unlink()

    def candidate_queue_fixture(self, root):
        from tools import run_a2_research_intake as caller
        raw=b'ticker,native_score,available_from\nS0,99,2020-01-01\nOTHER,100,2099-01-01\nOLD0,,\n'
        (root/'native.csv').write_bytes(raw)
        id_raw=identities(); (root/'identities.json').write_bytes(id_raw)
        source=dict(kind='RELATIVE_STRENGTH', file=dict(path='native.csv',sha256=h.digest(raw)),
            ticker_column='ticker', tickers=['S0','OLD0'], polarity='CANDIDATE', observed_at=T)
        request=dict(schema='a2-candidate-queue-files-v1',
            identities=dict(path='identities.json',sha256=h.digest(id_raw)),sources=[source])
        return caller,request

    def test_candidate_sources_join_existing_queue_without_score_or_freshness_admission(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); caller,request=self.candidate_queue_fixture(root)
            for kind in ('SEC_OWNERSHIP','SEC_13F','POST_DISCLOSURE','FUNDAMENTAL_EARNINGS','ESTIMATE_REVISION','FUSION_REVIEW'):
                request['sources'].append(dict(request['sources'][0],kind=kind,polarity='RISK_WATCH'))
            with patch('socket.socket',side_effect=RuntimeError('NETWORK_FORBIDDEN')):
                result=self.file_intake_prepare(root,caller,request)
                repeat=self.file_intake_prepare(root,caller,request)
            self.assertEqual(result,repeat)
            self.assertEqual(result['queue']['direct_score_contribution'],0)
            self.assertEqual(len(result['queue']['items']),1)  # S0 and OLD0 share one supplied security.
            item=result['queue']['items'][0]
            self.assertEqual(item['state'],'DATA_PENDING')
            self.assertEqual(len(item['membership_reasons']),14)
            self.assertEqual(set(item['channel_status'].values()),{'CONSUMER_RECEIPT_MISSING'})
            self.assertFalse(any(item['authority'].values()))
            self.assertFalse(result['proposal']['reuse_authorized'])
            self.assertEqual(result['source_freshness'],'NOT_VERIFIED')
            self.assertFalse(result['recurring_pipeline_connected'])
            self.assertEqual(len([r for r in result['read_set'] if r['role']=='candidate_csv']),1)
            self.assertEqual(result['source_independence'],'NOT_VERIFIED')
            for producer in result['producer_bindings']:
                self.assertEqual((producer['total_rows'],producer['selected_rows']),(3,2))
                self.assertIsNone(producer['source_publication_at'])
                self.assertFalse(producer['observation_is_publication'])
            # The native 99, blank, stale and future source cells never become scores/clocks.
            self.assertNotIn('native_score',str(result['queue']))
            self.assertEqual({r['valid_until'] for r in item['membership_reasons']},{''})

    def test_candidate_selection_and_identity_ambiguity_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); caller,request=self.candidate_queue_fixture(root)
            for tickers in (['MISSING'],['S0','S0'],[],['OTHER']):
                changed=copy.deepcopy(request); changed['sources'][0]['tickers']=tickers
                with self.subTest(tickers=tickers),self.assertRaises(caller.intake.IntakeError):
                    self.file_intake_prepare(root,caller,changed)
            values=json.loads(identities(2)); values['rows'][1]['tickers'].append('S0')
            raw=h.canonical(values); (root/'identities.json').write_bytes(raw)
            request['identities']['sha256']=h.digest(raw)
            with self.assertRaisesRegex(caller.intake.IntakeError,'CANDIDATE_EXACT_SECURITY_MAPPING'):
                self.file_intake_prepare(root,caller,request)

    def test_candidate_queue_refuses_hash_clock_schema_and_csv_conflicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); caller,request=self.candidate_queue_fixture(root)
            for field,value in (('observed_at','2099-01-01T00:00:00Z'),('kind','AUTO_BUY'),
                                ('polarity','BUY'),('ticker_column','absent')):
                changed=copy.deepcopy(request); changed['sources'][0][field]=value
                with self.subTest(field=field),self.assertRaises(caller.intake.IntakeError):
                    self.file_intake_prepare(root,caller,changed)
            request['sources']*=2
            with self.assertRaisesRegex(caller.intake.IntakeError,'CANDIDATE_DUPLICATE_SOURCE'):
                self.file_intake_prepare(root,caller,request)
            request['sources']=request['sources'][:1]
            for raw in (b'ticker,ticker\nS0,S0\n',b'ticker,x\nS0\n',b'ticker,x\nS0,1,2\n',b'\xff'):
                (root/'native.csv').write_bytes(raw)
                request['sources'][0]['file']['sha256']=h.digest(raw)
                with self.subTest(raw=raw),self.assertRaises(caller.intake.IntakeError):
                    self.file_intake_prepare(root,caller,request)
            (root/'native.csv').write_bytes(b'changed')
            with self.assertRaisesRegex(caller.intake.IntakeError,'FILE_HASH_MISMATCH'):
                self.file_intake_prepare(root,caller,request)

    def test_candidate_csv_has_separate_cap_with_shared_total_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); caller,request=self.candidate_queue_fixture(root)
            raw=b'ticker,x\nS0,\n'+(b'OTHER,'+b'x'*8000+b'\n')*550
            self.assertGreater(len(raw),h.MAX_BYTES)
            (root/'native.csv').write_bytes(raw)
            request['sources'][0].update(file=dict(path='native.csv',sha256=h.digest(raw)),tickers=['S0'])
            result=self.file_intake_prepare(root,caller,request)
            self.assertEqual(result['producer_bindings'][0]['total_rows'],551)
            with patch.object(caller.intake,'MAX_TOTAL_BYTES',len(raw)-1):
                with self.assertRaisesRegex(caller.intake.IntakeError,'FILE_BYTE_BUDGET|FILE_TOTAL_BUDGET'):
                    self.file_intake_prepare(root,caller,request)
            with (root/'native.csv').open('wb') as stream: stream.truncate(16*1024*1024+1)
            with self.assertRaisesRegex(caller.intake.IntakeError,'FILE_BYTE_BUDGET'):
                self.file_intake_prepare(root,caller,request)

    def retention_fixture(self, root, raw=b'ticker,price,technical,fundamentals\nS0,,,\n'):
        caller,request=self.candidate_queue_fixture(root)
        id_raw=identities(2); (root/'identities.json').write_bytes(id_raw)
        request['identities']['sha256']=h.digest(id_raw)
        (root/'native.csv').write_bytes(raw)
        request['sources'][0].update(file=dict(path='native.csv',sha256=h.digest(raw)),
                                    tickers=['S0','S1'])
        request['retain_missing_candidates']=True
        return caller,request

    def test_retention_keeps_exact_requested_security_without_a_producer_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);caller,request=self.retention_fixture(root)
            result=self.file_intake_prepare(root,caller,request)
            items=result['queue']['items']
            self.assertEqual([i['ticker'] for i in items],['S0','S1'])
            self.assertTrue(all(i['state']=='DATA_PENDING' for i in items))
            missing=items[1]['membership_reasons'][0]
            self.assertEqual(missing['source_quality'],'MISSING_PRODUCER_ROW')
            self.assertEqual(missing['reason_type'],'REQUESTED_CANDIDATE_DATA_PENDING')
            self.assertTrue(missing['source_event_id'].startswith('CANDIDATE_DATA_PENDING:'))
            binding=result['producer_bindings'][0]
            self.assertEqual((binding['total_rows'],binding['selected_rows'],binding['selected_tickers']), (1,1,1))
            self.assertEqual(binding['requested_tickers'],2)
            self.assertEqual(binding['missing_selected_tickers'],['S1'])
            self.assertEqual(binding['bindings'][1]['rows'],[])
            self.assertFalse(result['candidate_retention']['absence_is_rejection'])
            self.assertFalse(result['candidate_retention']['missing_values_imputed'])
            self.assertEqual(result['queue']['direct_score_contribution'],0)
            self.assertTrue(all(not any(i['authority'].values()) for i in items))
            self.assertFalse(result['proposal']['reuse_authorized'])
            self.assertIsNone(binding['source_publication_at'])
            self.assertFalse(result['recurring_pipeline_connected'])

    def test_retention_accepts_header_only_without_inventing_observations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);caller,request=self.retention_fixture(root,b'ticker\n')
            result=self.file_intake_prepare(root,caller,request)
            self.assertEqual(len(result['queue']['items']),2)
            binding=result['producer_bindings'][0]
            self.assertEqual((binding['total_rows'],binding['selected_rows'],binding['selected_tickers']),(0,0,0))
            self.assertEqual(binding['missing_selected_tickers'],['S0','S1'])
            self.assertTrue(all(not r['rows'] for r in binding['bindings']))
            self.assertTrue(all(i['next_action']=='LOOKUP_EXISTING_INPUTS_BEFORE_COLLECTION' for i in result['queue']['items']))
            self.assertFalse(result['candidate_retention']['collection_dispatched'])

    def test_retention_does_not_filter_negative_or_blank_metrics(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);raw=b'ticker,net_income,FCF,price,RS\nS0,-999,-999,,\nS1,,,,\n'
            caller,request=self.retention_fixture(root,raw)
            result=self.file_intake_prepare(root,caller,request)
            self.assertEqual(len(result['queue']['items']),2)
            self.assertEqual(result['producer_bindings'][0]['missing_selected_tickers'],[])
            self.assertTrue(all(i['membership_reasons'][0]['source_quality']=='UNVERIFIED_PRODUCER_OUTPUT' for i in result['queue']['items']))
            self.assertEqual((root/'native.csv').read_bytes(),raw)
            self.assertNotIn('net_income',str(result['queue']))

    def test_retention_is_explicit_strict_and_backwards_compatible(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);caller,request=self.retention_fixture(root)
            for policy in (None,0,1,'true',[],{}):
                changed=copy.deepcopy(request);changed['retain_missing_candidates']=policy
                with self.subTest(policy=policy),self.assertRaisesRegex(caller.intake.IntakeError,'CANDIDATE_RETENTION_POLICY'):
                    self.file_intake_prepare(root,caller,changed)
            for policy in (False,'omit'):
                changed=copy.deepcopy(request)
                if policy=='omit':del changed['retain_missing_candidates']
                else:changed['retain_missing_candidates']=False
                with self.subTest(policy=policy),self.assertRaisesRegex(caller.intake.IntakeError,'CANDIDATE_SELECTED_TICKER_MISSING'):
                    self.file_intake_prepare(root,caller,changed)

    def test_retention_never_invents_or_merges_ambiguous_security_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);caller,request=self.retention_fixture(root)
            changed=copy.deepcopy(request);changed['sources'][0]['tickers']=['UNKNOWN']
            with self.assertRaisesRegex(caller.intake.IntakeError,'CANDIDATE_EXACT_SECURITY_MAPPING'):
                self.file_intake_prepare(root,caller,changed)
            ids=json.loads(identities(2));ids['rows'][0]['tickers'].append('S1')
            raw=h.canonical(ids);(root/'identities.json').write_bytes(raw);request['identities']['sha256']=h.digest(raw)
            with self.assertRaisesRegex(caller.intake.IntakeError,'CANDIDATE_EXACT_SECURITY_MAPPING'):
                self.file_intake_prepare(root,caller,request)

    def test_retention_preserves_alias_and_cross_producer_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);caller,request=self.retention_fixture(root)
            request['sources'][0]['tickers']=['S0','OLD0','S1']
            second=copy.deepcopy(request['sources'][0]);second['kind']='FUNDAMENTAL_EARNINGS'
            request['sources'].append(second)
            result=self.file_intake_prepare(root,caller,request)
            self.assertEqual(len(result['queue']['items']),2)
            first=result['queue']['items'][0]
            self.assertEqual(len(first['membership_reasons']),4)
            self.assertEqual({r['ticker'] for r in first['membership_reasons']},{'S0','OLD0'})
            self.assertEqual({r['source_quality'] for r in first['membership_reasons']},{'UNVERIFIED_PRODUCER_OUTPUT','MISSING_PRODUCER_ROW'})
            self.assertEqual(len([r for r in result['read_set'] if r['role']=='candidate_csv']),1)

    def test_retention_keeps_hash_clock_csv_and_scope_guards(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);caller,request=self.retention_fixture(root)
            changed=copy.deepcopy(request);changed['sources'][0]['observed_at']='2099-01-01T00:00:00Z'
            with self.assertRaisesRegex(caller.intake.IntakeError,'CANDIDATE_OBSERVATION_CLOCK'):
                self.file_intake_prepare(root,caller,changed)
            changed=copy.deepcopy(request);changed['sources'][0]['tickers']=['S0']*1001
            with self.assertRaisesRegex(caller.intake.IntakeError,'ENTRY_BUDGET|CANDIDATE_SELECTION_COUNT'):
                self.file_intake_prepare(root,caller,changed)
            changed=copy.deepcopy(request);changed['auto_collect']=True
            with self.assertRaisesRegex(caller.intake.IntakeError,'CANDIDATE_REQUEST_FIELDS'):
                self.file_intake_prepare(root,caller,changed)
            (root/'native.csv').write_bytes(b'ticker,missing\nS0\n')
            with self.assertRaisesRegex(caller.intake.IntakeError,'FILE_HASH_MISMATCH'):
                self.file_intake_prepare(root,caller,request)
            request['sources'][0]['file']['sha256']=h.digest((root/'native.csv').read_bytes())
            with self.assertRaisesRegex(caller.intake.IntakeError,'CANDIDATE_CSV_ROWS'):
                self.file_intake_prepare(root,caller,request)

if __name__=='__main__': unittest.main()
