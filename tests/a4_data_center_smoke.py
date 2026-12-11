"""Actual paired-codec integration, deterministic as-of views and failed attempts."""
import copy
from datetime import datetime, timedelta
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import a4_data_center as d,a4_primary_sources as p,collect_a4_primary_data as c
from tools import a4_index_direction as index
from tools import a4_firstrate_sample_direction as sample
from tools import a4_a1_price_monitor as a1_prices, a4_ohlc_forward_capture as ohlc
from tools.macro_history_sources import encoded,digest
from tools.macro_research_checkpoint import LocalTransport
from tests.a4_primary_sources_smoke import NOW,archive,nyfed,retained_credit_input


def fetch(url,*args):
    feed=next(k for k,v in p.FEEDS.items() if v[0]==url)
    return nyfed(feed) if feed in {'sofr','tgcr','effr'} else archive(feed)


def capture(root,*,now=NOW,fetcher=fetch,transport=None,native=None):
    with patch.object(p,'now',return_value=now):
        c.collect(root,code_sha='a'*40,fetcher=fetcher,transport=transport,existing_input_root=native)
    return dict(root=str(root),execution_sha256=digest((root/'execution.json').read_bytes()))


def index_fixture(access,expires_at='2026-12-01T00:00:00Z'):
    access.mkdir()
    evidence={}
    for name in ('fred','sp500','nasdaq100'):
        raw=f'synthetic test permission {name}'.encode()
        (access/(name+'-permission.txt')).write_bytes(raw)
        evidence[name]=digest(raw)
    policy=encoded(dict(schema=index.POLICY,available_at='2026-10-01T00:00:00Z',
        expires_at=expires_at,purpose='PRIVATE_DESCRIPTIVE_RESEARCH',
        permissions=['KEYLESS_SCHEDULED_FRED_CSV','PRIVATE_DRIVE_RAW_AND_REPORT'],evidence_sha256=evidence))
    (access/'policy.json').write_bytes(policy)
    session=d.market.current_session(NOW)
    rows={series:f'DATE,{series}\n{session},{100+i}\n'.encode() for i,series in enumerate(index.SERIES)}
    return policy,rows


def sample_zip(ticker, closes):
    content = BytesIO()
    rows = ['Date,Open,High,Low,Close']
    rows.extend(f'{day},999,999,999,{close}' for day, close in closes)
    with ZipFile(content, 'w') as archive:
        archive.writestr(f'{ticker}_1day_sample.csv', '\n'.join(rows))
    return content.getvalue()


class DataCenterTests(unittest.TestCase):
    def test_firstrate_sample_pair_public_summary_and_delay(self):
        cutoff = '2026-11-18T09:47:00Z'
        spx = sample_zip('SPX', [('2026-11-16', 1234), ('2026-11-17', 1220)])
        ndx = sample_zip('NDX', [('2026-11-16', 5010), ('2026-11-17', 4970)])
        fetch = Mock(side_effect=[spx, ndx])
        current = sample.check(scheduled=True, fetch=fetch, now=lambda: cutoff)
        self.assertEqual([call.args[0] for call in fetch.call_args_list],
                         [sample.SAMPLES.format('SPX'), sample.SAMPLES.format('NDX')])
        self.assertEqual(current['status'], 'CURRENT_COMMON_SESSION')
        self.assertEqual(current['common_session'], '2026-11-17')
        self.assertEqual(current['attribution'], sample.ATTRIBUTION)
        self.assertEqual(current['series']['SP500']['original_sha256'], digest(spx))
        view = sample.render(current)
        self.assertIn('| 1 | DOWN | DOWN | DOWN |', view)
        self.assertIn('INCOMPLETE_WINDOW', view)
        self.assertNotIn('1234', view)
        self.assertNotIn('5010', view)
        self.assertNotIn(digest(spx), view)

        cutoff = '2026-11-19T09:47:00Z'
        ndx = sample_zip('NDX', [('2026-11-17', 4970), ('2026-11-18', 4999)])
        stale = sample.check(scheduled=True, fetch=Mock(side_effect=[spx, ndx]), now=lambda: cutoff)
        self.assertEqual(stale['status'], 'DELAYED_COMMON_SESSION')
        self.assertEqual(stale['common_session'], '2026-11-17')
        view = sample.render(stale)
        self.assertIn('SPX: `DELAYED` / latest 2026-11-17 / lag 1 sessions', view)
        self.assertIn('NDX: `CURRENT` / latest 2026-11-18 / lag 0 sessions', view)
        self.assertNotIn('Joint direction', view)

    def test_firstrate_sample_holidays_future_data_and_rollover(self):
        # Thanksgiving is closed; queued jobs must not report a superseded date.
        for cutoff, status in (('2026-11-27T09:47:00Z', 'SKIPPED_NON_TRADING_DAY'),
                               ('2026-11-18T21:40:00Z', 'SKIPPED_SESSION_ADVANCED')):
            with self.subTest(cutoff=cutoff):
                fetch = Mock()
                report = sample.check(scheduled=True, fetch=fetch, now=lambda: cutoff)
                self.assertEqual(report['status'], status)
                fetch.assert_not_called()
        cutoff = '2026-11-18T09:47:00Z'
        spx = sample_zip('SPX', [('2026-11-18', 1220)])
        ndx = sample_zip('NDX', [('2026-11-17', 4970)])
        broken = sample.check(scheduled=True, fetch=Mock(side_effect=[spx, ndx]), now=lambda: cutoff)
        self.assertEqual(broken['status'], 'NO_COMMON_SESSION')
        self.assertEqual(broken['series']['SP500']['status'], 'UNAVAILABLE')
        self.assertEqual(broken['series']['NASDAQ100']['status'], 'CURRENT')
        clock = Mock(side_effect=[cutoff, cutoff, cutoff, '2026-11-18T21:40:00Z'])
        rolled = sample.check(scheduled=True, fetch=Mock(side_effect=[spx, ndx]), now=clock)
        self.assertEqual(rolled['status'], 'SESSION_ROLLED')

    def test_firstrate_sample_schedule_is_read_only(self):
        import yaml
        path=Path(d.__file__).parents[1]/'.github/workflows/a4_firstrate_sample_direction.yml'
        raw=path.read_text(encoding='utf-8')
        workflow=yaml.load(raw,Loader=yaml.BaseLoader)
        self.assertEqual(workflow['on']['schedule'],[{'cron':'47 9 * * 2-6'}])
        self.assertEqual(workflow['permissions'],{'contents':'read'})
        checkout=workflow['jobs']['direction']['steps'][0]
        self.assertEqual(checkout['with']['sparse-checkout'].split(),['tools','docs'])
        self.assertIn('tools.a4_firstrate_sample_direction',raw)
        for forbidden in ('upload-artifact','rclone','secrets.','run_a4_research_cycle','a5_'):
            self.assertNotIn(forbidden,raw)

    def test_fred_index_direction_respects_common_sessions_and_preserves_gaps(self):
        cutoff='2026-11-18T04:11:00Z'
        sp=b'observation_date,SP500\n2026-11-12,100\n2026-11-13,102\n2026-11-16,101\n2026-11-17,.\n'
        nd=b'DATE,NASDAQ100\n2026-11-12,200\n2026-11-13,202\n2026-11-16,203\n2026-11-17,210\n'
        paired={'SP500':(sp,cutoff),'NASDAQ100':(nd,cutoff)}
        result=index.describe(paired,cutoff=cutoff)
        self.assertEqual(result['status'],'DELAYED_COMMON_SESSION')
        self.assertEqual(result['expected_session'],'2026-11-17')
        self.assertEqual(result['common_session'],'2026-11-16')
        self.assertEqual(result['series']['SP500']['lag_sessions'],1)
        self.assertEqual(result['series']['NASDAQ100']['lag_sessions'],0)
        self.assertEqual(result['horizons'][0]['direction'],'MIXED')
        self.assertEqual(result['horizons'][0]['from_session'],'2026-11-13')
        self.assertAlmostEqual(result['horizons'][0]['price_returns']['NASDAQ100'],203/202-1)
        gap=dict(paired,SP500=(sp.replace(b'2026-11-13,102\n',b''),cutoff))
        self.assertEqual(index.describe(gap,cutoff=cutoff)['horizons'][0]['status'],'INCOMPLETE_WINDOW')
        absent=index.describe(dict(paired,NASDAQ100=None),cutoff=cutoff)
        self.assertEqual(absent['status'],'NO_COMMON_SESSION')
        self.assertFalse(absent['horizons'])
        with self.assertRaisesRegex(ValueError,'INDEX_CAPTURE_CLOCK'):
            index.describe(dict(paired,SP500=(sp,'2026-11-18T04:12:00Z')),cutoff=cutoff)
        with self.assertRaisesRegex(ValueError,'duplicate_or_future_observation'):
            index.describe(dict(paired,SP500=(sp+b'2026-11-18,105\n',cutoff)),cutoff=cutoff)

    def test_fred_index_hosted_capture_and_private_catalog_require_bound_permission(self):
        import yaml
        workflow=yaml.safe_load((Path(d.__file__).parents[1]/'.github/workflows/daily_crisis_monitor.yml').read_text())
        step=next(item for item in workflow['jobs']['monitor']['steps'] if item.get('id')=='a4_data_center')
        self.assertIn('A4_INDEX_DIRECTION_POLICY_SHA256',step['env'])
        self.assertIn('a4_index_direction.collect_approved(index_root,index_policy)',step['run'])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            access=root/'permissions'
            body,rows=index_fixture(access)

            def fake_get(url):
                self.assertNotIn('api_key',url)
                return next(content for series,content in rows.items() if 'id='+series+'&' in url)

            with patch.object(index.fred,'utc_now',return_value=NOW), patch.object(index.fred,'request_bytes',side_effect=fake_get) as fetch_index:
                with self.assertRaisesRegex(ValueError,'INDEX_POLICY_HASH'):
                    index.collect_approved(access,'0'*64)
                fetch_index.assert_not_called()
                inputs=index.collect_approved(access,digest(body))
                self.assertEqual(fetch_index.call_count,2)

            transport=LocalTransport(root/'private')
            spec=capture(root/'capture')
            with patch.object(p,'now',return_value=NOW):
                catalog,receipt=d.build([spec],cutoff=NOW,output_dir=root/'view',transport=transport,
                    code_sha='a'*40,index_captures=inputs,index_policy_root=access,index_policy_sha256=digest(body))
            self.assertEqual(catalog['index_direction']['status'],'CURRENT_COMMON_SESSION')
            self.assertEqual(catalog['current_diagnosis']['status'],'DATA_BLOCKED')
            self.assertFalse(catalog['index_direction']['training_admitted'])
            self.assertEqual(transport.read(p.PREFIX+'/catalogs/'+receipt['catalog_sha256']+'.json'),encoded(catalog))
            execution_sha=digest(encoded(receipt))
            proof=json.loads(transport.read(p.PREFIX+'/index-verifications/'+execution_sha+'.json'))
            self.assertEqual(proof,dict(schema=index.VERIFICATION,execution_sha256=execution_sha,
                session=catalog['index_direction']['expected_session'],verified_at=NOW))
            for raw in [body,*rows.values()]:
                self.assertEqual(transport.read(p.PREFIX+'/objects/'+digest(raw)),raw)
            modified=d.index_identity()
            modified[Path(index.__file__).name]='0'*64
            with patch.object(d,'index_identity',return_value=modified),self.assertRaisesRegex(ValueError,'DATA_CENTER_INDEX_DIRECTION_CODE_CHANGED'):
                d.build([spec],cutoff=NOW,output_dir=root/'changed',index_captures=inputs,
                    index_policy_root=access,index_policy_sha256=digest(body))
            self.assertFalse((root/'changed').exists())
            (access/'sp500-permission.txt').write_bytes(b'changed')
            refused,_=d.build([spec],cutoff=NOW,output_dir=root/'refused',index_captures=inputs,
                index_policy_root=access,index_policy_sha256=digest(body))
            self.assertEqual(refused['index_direction']['status'],'BLOCKED')

    def test_fred_index_publication_stops_at_rights_and_session_boundaries(self):
        expired='2026-11-07T10:00:01+00:00'
        new_session='2026-11-09T21:16:00+00:00'
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            spec=capture(root/'capture')
            for boundary,when in (('policy_write',expired),('policy_write',new_session),
                                  ('catalog_read',new_session),('execution_read',new_session)):
                with self.subTest(boundary=boundary,when=when):
                    attempt=root/(boundary+'-'+when[:10])
                    attempt.mkdir()
                    access=attempt/'permissions'
                    policy,rows=index_fixture(access,expires_at=expired if when==expired else '2026-12-01T00:00:00Z')
                    inputs={series:(raw,NOW) for series,raw in rows.items()}
                    instant=NOW

                    class Rollover(LocalTransport):
                        remote_verified=True

                        def write(self,path,raw):
                            nonlocal instant
                            super().write(path,raw)
                            if boundary=='policy_write' and raw==policy:
                                instant=when

                        def read(self,path):
                            nonlocal instant
                            raw=super().read(path)
                            if (boundary=='catalog_read' and '/catalogs/' in path or
                                boundary=='execution_read' and '/index-executions/' in path):
                                instant=when
                            return raw

                    remote=Rollover(attempt/'remote')
                    with patch.object(p,'now',side_effect=lambda:instant),self.assertRaisesRegex(ValueError,
                        'DATA_CENTER_(PUBLICATION_FAILED|EXECUTION_READBACK_FAILED)'):
                        d.build([spec],cutoff=NOW,output_dir=attempt/'view',transport=remote,code_sha='a'*40,
                            index_captures=inputs,index_policy_root=access,index_policy_sha256=digest(policy))
                    if boundary=='policy_write':
                        self.assertEqual(remote.names(p.PREFIX+'/objects'),[digest(policy)])
                        self.assertFalse(remote.names(p.PREFIX+'/catalogs'))
                    self.assertEqual(len(remote.names(p.PREFIX+'/index-executions')),int(boundary=='execution_read'))
                    self.assertFalse(remote.names(p.PREFIX+'/index-verifications'))
                    self.assertFalse((attempt/'view/execution.json').exists())
                    failure=json.loads((attempt/'view/publication_failed.json').read_bytes())
                    self.assertEqual(failure['stage'],'EXECUTION_RECEIPT' if boundary=='execution_read' else 'CATALOG_OR_REPORT')

    def test_existing_core_originals_are_joined_without_admission_or_provider_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spec=capture(root/'capture')
            with patch.object(p,'capture',side_effect=AssertionError('provider called')):
                catalog,receipt=d.build([spec],cutoff=NOW,output_dir=root/'view')
            self.assertEqual(len(catalog['selected_sources']),6)
            self.assertTrue(all(s['status']=='VERIFIED_BYTES_ONLY' for s in catalog['selected_sources'].values()))
            self.assertEqual(catalog['current_diagnosis']['status'],'DATA_BLOCKED')
            self.assertEqual(catalog['historical_evaluation']['status'],'BLOCKED')
            self.assertEqual(catalog['future_view']['status'],'SCENARIO_CONTEXT_ONLY')
            self.assertFalse(catalog['future_view']['forecasts_calibrated'])
            self.assertFalse(catalog['source_admitted']);self.assertFalse(catalog['training_admitted'])
            self.assertEqual(catalog['provider_requests_executed'],0)
            self.assertEqual(len(catalog['learning']['missing_targets']),14)
            self.assertEqual(receipt['status'],'LOCAL_RESEARCH_INDEX_COMPLETE')

    def test_same_inputs_and_equivalent_utc_cutoff_reuse_catalog_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spec=capture(root/'capture')
            a,ar=d.build([spec],cutoff=NOW,output_dir=root/'one')
            b,br=d.build([spec],cutoff=NOW.replace('+00:00','Z'),output_dir=root/'two')
            self.assertEqual(ar['catalog_sha256'],br['catalog_sha256']);self.assertEqual(a,b)

    def test_future_capture_addition_does_not_change_prior_view(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);old=capture(root/'old')
            future=capture(root/'future',now=(p.clock(NOW)+timedelta(hours=1)).isoformat())
            a,ar=d.build([old],cutoff=NOW,output_dir=root/'one')
            b,br=d.build([old,future],cutoff=NOW,output_dir=root/'two')
            self.assertEqual(ar['catalog_sha256'],br['catalog_sha256']);self.assertEqual(a,b)
            audit=json.loads((root/'two/audit.json').read_bytes())
            self.assertEqual(audit['excluded_attempts'][0]['status'],'EXCLUDED_FUTURE_ATTEMPT')

    def test_latest_failed_capture_is_not_replaced_by_old_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);old=capture(root/'old');later=(p.clock(NOW)+timedelta(hours=1)).isoformat()
            def failure(url,*args):
                if url==p.FEEDS['h8'][0]:raise HTTPError(url,503,'unavailable',{},None)
                return fetch(url,*args)
            new=capture(root/'new',now=later,fetcher=failure)
            catalog,_=d.build([old,new],cutoff=later,output_dir=root/'view')
            self.assertEqual(catalog['selected_sources']['h8']['status'],'BLOCKED')
            self.assertEqual(catalog['selected_sources']['h8']['execution_sha256'],new['execution_sha256'])
            self.assertEqual(catalog['current_diagnosis']['report_mode'],'BLOCKED_LOCAL_DIAGNOSTIC_ONLY')

    def test_tampered_original_blocks_its_latest_feed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spec=capture(root/'capture');execution=json.loads((root/'capture/execution.json').read_bytes())
            meta=json.loads((root/'capture/archive/generations'/f"{execution['generation_sha256s'][0]}.json").read_bytes())
            (root/'capture/archive/objects'/meta['original_sha256']).write_bytes(b'changed')
            catalog,_=d.build([spec],cutoff=NOW,output_dir=root/'view')
            self.assertEqual(catalog['selected_sources']['sofr']['status'],'BLOCKED')
            self.assertEqual(catalog['current_diagnosis']['status'],'DATA_BLOCKED')

    def test_version_inventory_replays_only_latest_originals_without_duplicate_samples(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);old=capture(root/'old');later=(p.clock(NOW)+timedelta(hours=1)).isoformat()
            new=capture(root/'new',now=later)
            with patch.object(p,'read_generation',wraps=p.read_generation) as read:
                catalog,_=d.build([new,old],cutoff=later,output_dir=root/'view')
            # Six paired source reads. The A4 analysis re-normalizes inputs,
            # but does not call this archive-reader boundary again.
            self.assertEqual(read.call_count,6)
            self.assertEqual(sum(s['status']=='ARCHIVED_METADATA_ONLY' for s in catalog['sources']),6)
            self.assertTrue(all(s['execution_sha256']==new['execution_sha256'] for s in catalog['selected_sources'].values()))

    def test_late_publication_of_old_capture_does_not_displace_fresher_observations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);old=capture(root/'old');later=(p.clock(NOW)+timedelta(hours=1)).isoformat()
            new=capture(root/'new',now=later)
            raw=json.loads((root/'old/execution.json').read_bytes())
            raw['completed_at']=(p.clock(NOW)+timedelta(hours=2)).isoformat()
            body=encoded(raw);(root/'old/execution.json').write_bytes(body);old['execution_sha256']=digest(body)
            catalog,_=d.build([old,new],cutoff=raw['completed_at'],output_dir=root/'view')
            self.assertTrue(all(s['execution_sha256']==new['execution_sha256'] for s in catalog['selected_sources'].values()))

    def test_monetary_units_scopes_and_weekly_grain_remain_native(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spec=capture(root/'capture');catalog,_=d.build([spec],cutoff=NOW,output_dir=root/'view')
            h8=catalog['selected_sources']['h8']['series'];h41=catalog['selected_sources']['h41']['series']
            self.assertEqual(len(h8),20)
            deposits=next(r for r in h8 if r['series']=='deposits_all')
            reserves=next(r for r in h41 if r['series']=='reserves_week_average')
            self.assertEqual(deposits['native_frequency'],'weekly');self.assertEqual(deposits['observations'],1)
            self.assertEqual(deposits['latest']['unit'],'billions_usd');self.assertEqual(deposits['latest']['bank_aggregation'],'CB')
            self.assertEqual(reserves['latest']['unit'],'millions_usd')
            self.assertEqual(reserves['latest']['measurement_basis'],'WEEK_AVERAGE')
            self.assertEqual(reserves['historical_use'],'FORWARD_CAPTURE_ONLY')

    def test_old_request_is_not_used_as_a_current_native_operand(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spec=capture(root/'capture')
            catalog,_=d.build([spec],cutoff=(p.clock(NOW)+timedelta(days=4)).isoformat(),output_dir=root/'view')
            self.assertEqual(catalog['current_diagnosis']['status'],'DATA_BLOCKED')
            req=json.loads((root/'view/inputs/request.json').read_bytes())
            self.assertFalse(any(s['kind'].startswith('risk_') for s in req['inputs']))

    def test_unreviewed_learning_policy_does_not_read_a_payload(self):
        with patch.object(d.cycle,'load_learning',side_effect=AssertionError('unreviewed original read')):
            value=d.learning_readiness('/unused/private',None,NOW)
        self.assertEqual(value['status'],'BLOCKED');self.assertFalse(value['model_fit_performed'])

    def test_focused_benchmark_readiness_uses_actual_session_records(self):
        from tests.a4_macro_learning_smoke import fixture
        payload,policy,resolve=fixture()
        payload['prices']['QQQ']=copy.deepcopy(payload['prices']['SPY'])
        binding=next(iter(policy['source_bindings'].values()))
        binding['source_ids'].append('price:QQQ')
        policy['input_pins']=[d.digest(d.encoded(payload))]
        with patch.object(d.cycle,'load_learning',return_value=(payload,policy,resolve)):
            out=d.learning_readiness('/synthetic',d.digest(d.encoded(policy)),payload['cutoff'])
        self.assertEqual(out['status'],'PARTIAL_VALIDATED_INPUTS')
        self.assertEqual(out['benchmark_research_status'],'VALIDATED_BENCHMARK_INPUTS_NOT_EXECUTED')
        self.assertEqual(out['missing_benchmark_targets'],[])
        self.assertEqual(len(out['missing_targets']),12)
        self.assertEqual(out['target_prices']['QQQ']['valid_prices'],len(payload['sessions']))
        self.assertFalse(out['model_fit_performed'])
        for row in payload['prices']['QQQ']:row['value']=None
        policy['input_pins']=[d.digest(d.encoded(payload))]
        with patch.object(d.cycle,'load_learning',return_value=(payload,policy,resolve)):
            out=d.learning_readiness('/synthetic',d.digest(d.encoded(policy)),payload['cutoff'])
        self.assertEqual(out['benchmark_research_status'],'BLOCKED')
        self.assertEqual(out['missing_benchmark_targets'],['QQQ'])
        self.assertEqual(out['target_prices']['QQQ']['valid_prices'],0)

    def test_bad_benchmark_price_basis_does_not_open_focused_readiness(self):
        from tests.a4_macro_learning_smoke import fixture
        payload,policy,resolve=fixture()
        for row in payload['prices']['SPY']:row['return_basis']='RAW_UNADJUSTED'
        policy['input_pins']=[d.digest(d.encoded(payload))]
        with patch.object(d.cycle,'load_learning',return_value=(payload,policy,resolve)):
            out=d.learning_readiness('/synthetic',d.digest(d.encoded(policy)),payload['cutoff'])
        self.assertEqual(out['status'],'BLOCKED')
        self.assertEqual(out['benchmark_research_status'],'BLOCKED')

    def test_policy_expiry_at_execution_blocks_old_benchmark_inputs(self):
        from tests.a4_macro_learning_smoke import fixture
        payload,policy,resolve=fixture()
        policy['expires_at']=(p.clock(payload['cutoff'])+timedelta(minutes=10)).isoformat()
        cutoff=(p.clock(payload['cutoff'])+timedelta(minutes=20)).isoformat()
        with patch.object(d.cycle,'load_learning',return_value=(payload,policy,resolve)):
            out=d.learning_readiness('/synthetic',d.digest(d.encoded(policy)),cutoff)
        self.assertEqual(out['status'],'BLOCKED')
        self.assertEqual(out['benchmark_research_status'],'BLOCKED')
        self.assertEqual(out['target_prices'],{})

    def test_duplicate_wrong_pin_existing_output_and_overlapping_root_refuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spec=capture(root/'capture')
            for specs,out in [([spec,spec],root/'duplicate'),
                ([dict(spec,execution_sha256='0'*64)],root/'wrong'),([spec],root/'capture'),([spec],root/'capture/inside')]:
                with self.assertRaises(ValueError):d.build(specs,cutoff=NOW,output_dir=out)

    def test_read_budget_is_shared_across_source_readers(self):
        budget={'bytes':0}
        class T:
            def read(self,path):return b'1234'
        a=d.OriginalReader(T(),budget=budget);b=d.OriginalReader(T(),budget=budget)
        with patch.object(d,'MAX_BYTES',7):
            a.read(p.PREFIX+'/objects/'+'a'*64)
            with self.assertRaises(ValueError):b.read(p.PREFIX+'/objects/'+'b'*64)
        with self.assertRaises(ValueError):a.read(p.PREFIX+'/objects/../secrets')

    def test_publication_receipt_failure_leaves_a_separate_failure_witness(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);remote=LocalTransport(root/'remote');spec=capture(root/'capture',transport=remote)
            class FailReceipt:
                remote_verified=True
                def read(self,path):return remote.read(path)
                def write(self,path,raw):
                    if '/index-executions/' in path:raise ValueError('synthetic')
                    remote.write(path,raw)
            with self.assertRaises(ValueError):d.build([spec],cutoff=NOW,output_dir=root/'view',transport=FailReceipt(),code_sha='b'*40)
            failure=json.loads((root/'view/publication_failed.json').read_bytes())
            self.assertEqual(failure['stage'],'EXECUTION_RECEIPT')

    def test_legacy_metadata_does_not_admit_originals_or_repair_a_missing_execution(self):
        catalog=dict(schema='long-history-catalog-v1',generation=1,datasets={'current/UNRATE':{'status':'COLLECTED'}},
            eligible_for_selector=False,locations={})
        catalog_raw=encoded(catalog);commit=dict(schema='long-history-commit-v1',generation=1,parent=None,
            catalog=digest(catalog_raw),created_at=NOW,run_id='fixture')
        commit_raw=encoded(commit);sha=digest(commit_raw)
        class Metadata:
            def names(self,path):return [sha] if path.endswith('/commits') else []
            def read(self,path):return commit_raw if '/commits/' in path else catalog_raw
        value=d.lake_metadata(Metadata(),NOW)
        self.assertEqual(value['status'],'METADATA_ONLY');self.assertEqual(value['matching_execution_metadata'],[])
        self.assertFalse(value['execution_verified']);self.assertFalse(value['original_packs_verified'])
        self.assertFalse(value['training_admitted'])

    def test_legacy_fork_or_quota_does_not_fall_back_to_a_previous_catalog(self):
        class Broken:
            def names(self,path):raise ValueError('quota')
        self.assertEqual(d.lake_metadata(Broken(),NOW)['status'],'METADATA_BLOCKED')

    def test_future_legacy_commit_and_receipts_do_not_change_a_prior_view(self):
        with tempfile.TemporaryDirectory() as tmp:
            remote=LocalTransport(Path(tmp)/'remote')
            def put(folder,value):
                raw=encoded(value);sha=digest(raw);remote.write('long-history-v1/'+folder+'/'+sha,raw);return sha
            catalog=put('catalogs',dict(schema='long-history-catalog-v1',generation=1,
                datasets={'current/UNRATE':{'status':'COLLECTED'}},eligible_for_selector=False,locations={}))
            commit=put('commits',dict(schema='long-history-commit-v1',generation=1,parent=None,
                catalog=catalog,created_at=NOW,run_id='fixture'))
            receipt=put('executions',dict(schema='long-history-execution-v1',commit_sha256=commit,created_at=NOW))
            a=d.lake_metadata(remote,NOW)
            later=(p.clock(NOW)+timedelta(hours=1)).isoformat()
            # The future catalog need not be readable to reproduce the earlier view.
            future_catalog='f'*64
            future_commit=put('commits',dict(schema='long-history-commit-v1',generation=2,parent=commit,
                catalog=future_catalog,created_at=later,run_id='future'))
            put('executions',dict(schema='long-history-execution-v1',commit_sha256=future_commit,created_at=later))
            put('executions',dict(schema='long-history-execution-v1',commit_sha256=commit,created_at=later))
            b=d.lake_metadata(remote,NOW)
            self.assertEqual(a,b)
            self.assertEqual(b['matching_execution_metadata'],[receipt])
            self.assertEqual(b['generation'],1)
            self.assertEqual(d.lake_metadata(remote,later)['status'],'METADATA_BLOCKED')

    def test_matching_legacy_receipt_with_missing_clock_is_not_admitted_as_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            remote=LocalTransport(Path(tmp)/'remote')
            catalog=encoded(dict(schema='long-history-catalog-v1',generation=1,
                datasets={},eligible_for_selector=False,locations={}))
            csha=digest(catalog);remote.write('long-history-v1/catalogs/'+csha,catalog)
            commit=encoded(dict(schema='long-history-commit-v1',generation=1,parent=None,
                catalog=csha,created_at=NOW,run_id='fixture'))
            sha=digest(commit);remote.write('long-history-v1/commits/'+sha,commit)
            receipt=encoded(dict(commit_sha256=sha));remote.write('long-history-v1/executions/'+digest(receipt),receipt)
            self.assertEqual(d.lake_metadata(remote,NOW)['status'],'METADATA_BLOCKED')

    def test_native_original_is_archived_and_remote_reference_replays_without_an_original_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);native=root/'native';native.mkdir();body=b'[]';sha=digest(body)
            request=dict(schema=d.market.REQUEST_SCHEMA_V2,market='US',session=d.market.current_session(NOW),available_at=NOW,
                expires_at=(p.clock(NOW)+timedelta(days=1)).isoformat(),inputs=[dict(kind='risk_context',path='context.json',
                sha256=sha,status='COLLECTED',collected_at=NOW)])
            raw=encoded(request);(native/'request.json').write_bytes(raw);(native/'request.sha256').write_text(digest(raw))
            (native/'context.json').write_bytes(body)
            remote=LocalTransport(root/'remote');spec=capture(root/'capture',transport=remote,native=native)
            a,ar=d.build([spec],cutoff=NOW,output_dir=root/'one',transport=remote,code_sha='b'*40)
            self.assertEqual(remote.read(p.PREFIX+'/objects/'+sha),body)
            sparse=d.restore_reference(remote,spec['execution_sha256'],root/'reference',cutoff=NOW)
            self.assertFalse((root/'reference/archive').exists())
            b,br=d.build([sparse],cutoff=NOW,output_dir=root/'two',source_transport=remote)
            self.assertEqual(ar['catalog_sha256'],br['catalog_sha256']);self.assertEqual(a,b)
            self.assertEqual(b['native_input_state']['status'],'ORIGINAL_HASHES_VERIFIED')

    def test_rebound_native_request_is_not_authorized_by_its_self_computed_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);remote=LocalTransport(root/'remote');spec=capture(root/'capture',transport=remote)
            path=root/'capture/inputs/request.json';request=json.loads(path.read_bytes())
            body=b'[]';sha=digest(body);request['inputs'].append(dict(kind='risk_context',path='context.json',
                sha256=sha,status='COLLECTED',collected_at=NOW))
            path.write_bytes(encoded(request));(root/'capture/inputs/context.json').write_bytes(body)
            catalog,_=d.build([spec],cutoff=NOW,output_dir=root/'view')
            self.assertEqual(catalog['native_input_state']['status'],'BLOCKED')
            result=json.loads((root/'view/inputs/request.json').read_bytes())
            self.assertFalse(any(r['kind']=='risk_context' for r in result['inputs']))

    def test_credit_originals_survive_collection_index_publication_and_cold_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);request,bodies=retained_credit_input(root/'native');remote=LocalTransport(root/'remote')
            spec=capture(root/'capture',transport=remote,native=root/'native')
            a,ar=d.build([spec],cutoff=NOW,output_dir=root/'one',transport=remote,code_sha='b'*40)
            for original in request['inputs'][1:3]:
                self.assertEqual(remote.read(p.PREFIX+'/objects/'+original['sha256']),bodies[original['path']])
            sparse=d.restore_reference(remote,spec['execution_sha256'],root/'reference',cutoff=NOW)
            with patch.object(p,'capture',side_effect=AssertionError('provider called')):
                b,br=d.build([sparse],cutoff=NOW,output_dir=root/'two',source_transport=remote)
            self.assertEqual(a,b);self.assertEqual(ar['catalog_sha256'],br['catalog_sha256'])
            self.assertEqual(b['native_input_state']['operands'],1)
            self.assertEqual(b['native_input_state']['credit_originals'],2)
            report=json.loads((root/'two/market_analysis.json').read_bytes())
            self.assertEqual(report['macro_direction_inputs']['hy_oas']['value'],3.2)
            self.assertEqual(report['macro_direction_inputs']['ig_oas']['available_at'],NOW)
            self.assertEqual(report['status'],'DATA_BLOCKED')
            self.assertFalse(br['model_fit_performed']);self.assertFalse(br['training_admitted'])

    def test_changed_newest_credit_original_never_falls_back_to_an_older_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);_,bodies=retained_credit_input(root/'native');remote=LocalTransport(root/'remote')
            first=capture(root/'first',transport=remote,native=root/'native')
            later=(p.clock(NOW)+timedelta(minutes=1)).isoformat()
            second=capture(root/'second',now=later,transport=remote,native=root/'native')
            (root/'second/inputs/native'/digest(bodies['hy.csv'])).write_bytes(b'tampered')
            catalog,_=d.build([first,second],cutoff=later,output_dir=root/'view')
            self.assertEqual(catalog['native_input_state']['status'],'BLOCKED')
            self.assertEqual(catalog['native_input_state']['credit_originals'],0)
            request=json.loads((root/'view/inputs/request.json').read_bytes())
            self.assertFalse(any(c.retained_source_input(s) for s in request['inputs']))

    def test_legacy_v1_core_receipt_is_read_without_rewriting_its_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spec=capture(root/'capture');path=root/'capture/execution.json';value=json.loads(path.read_bytes())
            for key in ('requested_feeds','economic_inputs_enabled','financing_inputs_enabled'):value.pop(key,None)
            raw=encoded(value);path.write_bytes(raw);spec['execution_sha256']=digest(raw)
            catalog,_=d.build([spec],cutoff=NOW,output_dir=root/'view')
            self.assertTrue(catalog['attempts'][0]['legacy_core_profile_inferred'])
            self.assertEqual(set(catalog['selected_sources']),set(c.FEED_ORDER))
            self.assertEqual(digest(path.read_bytes()),spec['execution_sha256'])
            value['generation_sha256s'].append('0'*64);value['originals']=7
            raw=encoded(value);path.write_bytes(raw);spec['execution_sha256']=digest(raw)
            with self.assertRaises(ValueError):d.build([spec],cutoff=NOW,output_dir=root/'extended')

    def test_failed_remote_attempt_does_not_require_unpublished_generation_objects(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);remote=LocalTransport(root/'remote')
            def failure(url,*args):
                if url==p.FEEDS['h8'][0]:raise HTTPError(url,503,'unavailable',{},None)
                return fetch(url,*args)
            spec=capture(root/'capture',transport=remote,fetcher=failure)
            catalog,receipt=d.build([spec],cutoff=NOW,output_dir=root/'view',transport=remote,code_sha='b'*40)
            self.assertFalse(receipt['selected_core_verified']);self.assertEqual(receipt['analysis_publication'],[])
            self.assertTrue(all(s['status']=='BLOCKED' for s in catalog['selected_sources'].values()))

    def test_changed_code_or_locator_during_build_fails_before_catalog_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spec=capture(root/'capture');before=d.index_identity();after=dict(before)
            after['research_data_access.json']='0'*64
            with patch.object(d,'index_identity',side_effect=[before,after]),self.assertRaises(ValueError):
                d.build([spec],cutoff=NOW,output_dir=root/'view')
            self.assertFalse((root/'view/catalog.json').exists())

    def test_descriptive_history_keeps_exact_weekly_changes_and_is_not_predictive(self):
        rows=[]
        for i in range(5):
            date=(p.day('2026-09-02')+timedelta(weeks=i)).isoformat()
            for key,value in [('tga_week_average',i*i),('reserves_week_average',100-2*i*i)]:
                rows.append(dict(logical_id=key,observation_date=date,value=value,available_at=NOW,
                    frequency='weekly',unit='millions_usd',measurement_basis='WEEK_AVERAGE',seasonal_basis='NSA'))
        result=d.describe_weekly_history(rows,'h41',NOW)[0]
        self.assertEqual(result['paired_changes'],4);self.assertAlmostEqual(result['pearson_correlation'],-1)
        self.assertFalse(result['historical_decision_tested']);self.assertFalse(result['predictive_evidence'])
        future=dict(rows[-1],observation_date='2026-12-02',available_at='2026-12-03T00:00:00Z',value=999)
        self.assertEqual(d.describe_weekly_history(rows+[future],'h41',NOW)[0],result)
        missing=[r for r in rows if r['observation_date']!='2026-09-16']
        self.assertEqual(d.describe_weekly_history(missing,'h41',NOW)[0]['paired_changes'],2)

    def test_description_refuses_duplicate_vintages_and_does_not_fill_constant_correlation(self):
        rows=[]
        for i in range(5):
            for key,value in [('deposits_all',100+i),('loans_all',100+i*i),('cash_assets_all',50)]:
                rows.append(dict(logical_id=key,observation_date=(p.day('2026-09-02')+timedelta(weeks=i)).isoformat(),
                    value=value,available_at=NOW,frequency='weekly',unit='billions_usd',
                    measurement_basis='WEDNESDAY_LEVEL',seasonal_basis='SA',bank_aggregation='CB'))
        result=d.describe_weekly_history(rows,'h8',NOW)
        self.assertTrue(all(r['pearson_correlation'] is None for r in result))
        with self.assertRaises(ValueError):d.describe_weekly_history(rows+[dict(rows[0])],'h8',NOW)


class A1PriceMonitorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        dates = a1_prices.mcal.get_calendar("NYSE").schedule(
            start_date="2025-10-01", end_date="2026-11-17").tail(a1_prices.HISTORY)
        cls.sessions = list(dates.index.strftime("%Y-%m-%d"))
        ticks = range(a1_prices.HISTORY)
        up, down = [100 + i/10 for i in ticks], [100 - i/10 for i in ticks]
        def bars(values):
            return dict(close=values, raw_close=values, volume=[1000] * len(values))
        prices = {f"S{i}": bars(up if i % 2 else down) for i in range(a1_prices.COHORT_SIZE)}
        prices.update(SPY=bars(up), QQQ=bars([None] * (len(up) - 22) + down[-22:]))
        cls.bundle = dict(schema="a4-a1-price-bundle-v1", price_basis=a1_prices.BASIS,
            sessions=cls.sessions, prices=prices, a1_run_id=1,
            a1_checkpoint_sha256="a"*64, readback_sha256="b"*64)
        cls.source = dict(completed_at="2026-11-18T02:00:00Z", state="COMPLETE", run_id=1,
            session="2026-11-17", coverage_updates=dict.fromkeys(prices, "2026-11-17"))
        cls.cutoff = datetime.fromisoformat("2026-11-18T10:00:00+00:00")

    def reviewed_current_fixture(self):
        """Real Source review/replay helpers; replace only private I/O boundaries."""
        import gzip
        from urllib.parse import urlencode
        from tools import alpaca_sip_managed_refresh as managed
        from tools import reconcile_a1_managed_close as reconciliation

        f = self.current_fixture()
        ids, files, parents = f["ids"], f["files"], f["parents"]
        ids.update(data="private-source-data", evidence="private-source-evidence",
                   previous_journal="private-previous-journal")
        folders = {ids[key] for key in ("analysis", "legacy_journal", "journal",
                                       "data", "evidence", "previous_journal")}
        parents.update(dict.fromkeys(folders, ids["root"]))

        def check(name, parent, folder=True):
            if parents.get(name) != parent or folder != (name in folders):
                raise ValueError("DRIVE_PARENT")

        f["drive"].check.side_effect = check

        def put(value, parent=None):
            raw = value if isinstance(value, bytes) else encoded(value)
            fid = "private-proof-" + str(len(files))
            files[fid] = raw
            parents[fid] = parent or ids["evidence"]
            return dict(file_id=fid, bytes=len(raw), sha256=digest(raw))

        names = sorted(f["bundle"]["prices"])
        held, observed = {"S0", "S1"}, set(names) - {"S0", "S1"}
        control = f["source_control"]
        quota = dict.fromkeys(managed.KEYS, 100)
        control.update(authorized_tickers=names, max_symbols_per_run=608, max_runs=1,
            private_data_folder_id=ids["data"], evidence_folder_id=ids["evidence"],
            credential_binding="2"*64, inventory_sha256="3"*64,
            per_run_allowance=quota, opening_usage=dict.fromkeys(managed.TOTAL_KEYS, 10),
            cumulative_ceiling=dict.fromkeys(managed.TOTAL_KEYS, 10_000))
        rights = dict(schema="a1-reviewed-account-rights-v1", credential_binding=control["credential_binding"],
            purpose="PRIVATE_NONCOMMERCIAL_RESEARCH", provider="alpaca", historical_sip_allowed=True,
            private_retention_allowed=True, source_documents=[put(b"fixture supplier source")])
        control["rights_ref"] = put(rights)
        f["supplier_document"] = rights["source_documents"][0]
        original = {key:value for key,value in control.items() if key != "approval_reference"}
        original.update(journal_folder_id=ids["previous_journal"],
                        not_before="2026-11-17T00:00:00Z", expires_at="2026-11-17T12:00:00Z")
        control.update(not_before="2026-11-18T00:00:00Z", expires_at="2026-11-18T12:00:00Z")
        debit = dict(quota, active_seconds=managed.JOB_RESERVATION_SECONDS, dispatches=1)
        control["opening_usage"] = {key:original["opening_usage"][key]+debit[key] for key in debit}

        def groups(day, head, stamp, index, cohort=observed):
            cap, result = a1_prices.capture, []
            end = (datetime.fromisoformat(day)+timedelta(days=1)).date().isoformat()
            for offset in range(0, len(cohort), cap.GROUP_SIZE):
                members = sorted(cohort)[offset:offset+cap.GROUP_SIZE]
                bars = {}
                for name in members:
                    price = f["bundle"]["prices"][name]["close"][index]
                    bars[name] = [dict(t=day+"T05:00:00Z", o=price, h=price, l=price,
                                       c=price, v=f["bundle"]["prices"][name]["volume"][index])]
                response = encoded(dict(bars=bars, next_page_token=None))
                member = digest(response)+".json"
                assets = []
                for name in members:
                    identity = encoded(dict(symbol=name, **{"class":"us_equity"},
                        id="00000000-0000-0000-0000-000000000001", exchange="NYSE", status="active"))
                    assets.append(dict(symbol=name, url="https://paper-api.alpaca.markets/v2/assets/"+name,
                        collected_at_utc=stamp, http_status=200, response_utf8=identity.decode(),
                        sha256=digest(identity)))
                manifest = dict(schema=cap.SCHEMA, source=cap.SOURCE, symbols=members,
                    collected=members, no_bars=[], seed_sha256=control["inventory_sha256"],
                    source_sha=head, start=day, end=end, asof=day, raw_adjustments=["raw","split"],
                    pit_verified=False, historical_identity_verified=False, commercial_use_authorized=False,
                    source_admission=False, asset_precheck=assets,
                    cohort_scope=dict(task_key="R1000-REVIEWED-CURRENT-TEST", namespace="managed-refresh-v1",
                                      input_sha256=control["inventory_sha256"]),
                    pages=[dict(member=member, sha256=digest(response), bytes=len(response), page=0,
                                symbols=members, adjustment=basis) for basis in ("raw","split")])
                raw = cap.zip_bytes({member:response, "capture.json":encoded(manifest)})
                rows = [row for name in members for basis in ("raw","split")
                        for row in cap.normalize(bars[name], name, basis, day, end)]
                normalized = gzip.compress(b"".join(encoded(row) for row in rows), mtime=0)
                raw_ref, norm_ref = put(raw, ids["data"]), put(normalized, ids["data"])
                receipt = dict(manifest, pages=2, rows=len(rows), raw_object=raw_ref, normalized_object=norm_ref)
                receipt_ref = put(receipt, ids["data"])
                result.append(dict(objects=[raw_ref,norm_ref,receipt_ref], collection_started_at=stamp,
                    collection_finished_at=stamp, capture_membership_hint={"symbols":members}))
            return result

        original_head, old_day = "a"*40, "2026-11-16"
        reserve = dict(schema="a1-managed-run-checkpoint-v1", run_id=900, source_sha=original_head,
                       control_sha256=managed.sha(original), state="RESERVED", slot=1,
                       reserved_allowance=quota, created_at="2026-11-17T00:01:00Z")
        reserve_ref = put(reserve, ids["previous_journal"])
        terminal = dict(schema="a1-managed-run-checkpoint-v1", run_id=900, source_sha=original_head,
            control_sha256=managed.sha(original), state="BLOCKED", slot=1, parent_sha256=reserve_ref["sha256"],
            session=old_day, completed_at="2026-11-17T00:05:00Z", rows=1212, reused=[],
            held=dict.fromkeys(held,"INACTIVE_OR_UNSUPPORTED_ASSET"),
            coverage_updates=dict.fromkeys(observed,old_day),
            receipts=groups(old_day, original_head, "2026-11-17T00:02:00Z", -2))
        terminal_ref = put(terminal, ids["previous_journal"])
        lifecycle = {name:dict(state="OFFICIAL_SUSPENSION_BEFORE_REGULAR_OPEN", session=old_day,
            closing_bar=None, issuer_cik="0000000001", venue="NYSE", evidence=[
                "https://www.sec.gov/Archives/edgar/data/1/000000000000000001/fixture.htm"])
                     for name in held}
        usage = dict.fromkeys(managed.KEYS, 9)
        audit = dict(schema="a1-close-coverage-lifecycle-audit-v1",
            status="RESEARCH_RECONCILED_PENDING_PRODUCTION_ADMISSION",
            source_checkpoint_sha256=terminal_ref["sha256"], source_reservation_sha256=reserve_ref["sha256"],
            meter_artifact_sha256="4"*64, meter_usage=usage, source_run_id=900, source_head_sha=original_head,
            session=old_day, lifecycle=lifecycle)
        request = dict(schema=reconciliation.REQUEST, session=old_day, expires_at="2026-11-17T12:00:00Z",
            original_control=put(original), original_owner_comment=18, original_artifact_id=899,
            original_artifact_sha256="4"*64, reservation=reserve_ref, terminal=terminal_ref,
            lifecycle_audit=put(audit))
        request_ref = put(request)
        evidence = dict(schema="a1-managed-close-completion-v1", status="COMPLETE_RESEARCH_ONLY",
            session=old_day, request_sha256=request_ref["sha256"],
            original_checkpoint_sha256=terminal_ref["sha256"], original_reservation_sha256=reserve_ref["sha256"],
            lifecycle_audit_sha256=request["lifecycle_audit"]["sha256"],
            original_meter_artifact_sha256="4"*64, source_admission=False, pit_verified=False,
            economic_authority=False, code_sha=original_head, review_comment_id=19,
            original_reserved_allowance=quota, original_state="BLOCKED", original_run_id=900,
            original_head_sha=original_head, original_usage=usage, roster_count=608, observed_close_count=606,
            official_nontrading_count=2, official_nontrading_symbols=sorted(held), rows=1212,
            original_groups=len(terminal["receipts"]))
        completion_ref = put(evidence)
        target = dict(schema="a1-managed-close-continuation-lifecycle-v1", session=self.source["session"],
            observed_at="2026-11-17T12:00:00Z", expires_at="2026-11-18T12:00:00Z",
            lifecycle={name:dict(row,session=self.source["session"]) for name,row in lifecycle.items()})
        f["target_lifecycle"] = target
        control["reviewed_close_continuation"] = dict(artifact_id=902, target_session=self.source["session"],
            request=request_ref, completion=completion_ref, target_lifecycle=put(target))
        control["source_history_sha256"] = "5"*64
        opening = dict(schema="a1-managed-opening-accounting-v1", opening_usage=control["opening_usage"],
            credential_binding=control["credential_binding"], source_history_sha256=control["source_history_sha256"],
            original_campaigns_unchanged=True, unresolved_costs_reserved=True,
            source_documents=[put(b"fixture opening accounting source")])
        control["opening_evidence_ref"] = put(opening)
        control["opening_evidence_sha256"] = control["opening_evidence_ref"]["sha256"]
        bootstrap = dict(schema="a1-managed-reuse-bootstrap-v1", inventory_sha256=control["inventory_sha256"],
            opening_usage=control["opening_usage"], opening_evidence_sha256=control["opening_evidence_sha256"],
            groups=[dict(provider="alpaca_sip", symbols=group["capture_membership_hint"]["symbols"],
                         receipt=group["objects"][-1]) for group in terminal["receipts"]])
        control["bootstrap_ref"] = put(bootstrap)
        control["approval_reference"] = managed.managed.A0+"#issuecomment-20"
        previous_run = dict(id=900, run_attempt=1, event="workflow_dispatch", head_branch="master",
                            status="completed", created_at="2026-11-17T00:00:20Z")
        history_path = "/actions/workflows/"+managed.WORKFLOW+"/runs?"+urlencode(
            dict(created=">="+original["not_before"],per_page=100))
        f["observations"][history_path] = dict(total_count=1, workflow_runs=[previous_run])
        run = dict(id=901, head_sha=original_head, head_branch="master", path=reconciliation.WORKFLOW,
            repository={"full_name":a1_prices.REPOSITORY}, head_repository={"full_name":a1_prices.REPOSITORY},
            event="workflow_dispatch", run_attempt=1, status="completed", conclusion="success",
            updated_at="2026-11-17T02:00:00Z")
        f["observations"]["/actions/runs/901"] = run
        hosted = dict(evidence, completion_sha256=completion_ref["sha256"], receiving_run_id=901,
                      private_readback_verified=True)
        stream = BytesIO()
        with ZipFile(stream,"w") as z:
            z.writestr("receipt.json", encoded(hosted))
        reviewed_archive = stream.getvalue()
        f["observations"]["/actions/artifacts/902"] = dict(id=902, expired=False,
            size_in_bytes=len(reviewed_archive), digest="sha256:"+digest(reviewed_archive),
            name="a1-close-reconciliation-901-1", workflow_run=dict(id=901,head_sha=original_head))
        review_record = dict(request_sha256=request_ref["sha256"], head_sha=original_head, session=old_day,
            expires_at=request["expires_at"], regular_session_suspensions_reviewed=True,
            private_archival_reuse_reviewed=True)
        comment = dict(id=19, author_association="OWNER", user={"type":"User"},
            issue_url="https://api.github.com/"+reconciliation.REPO+"/issues/448",
            created_at="2026-11-17T01:00:00Z", updated_at="2026-11-17T01:00:00Z",
            body=reconciliation.TAG+encoded(review_record).decode())
        f["observations"]["/issues/comments/19"] = comment

        def archive(artifact_id,destination,limit):
            self.assertIn(artifact_id,(9,902))
            raw = f["archive"] if artifact_id==9 else reviewed_archive
            self.assertLessEqual(len(raw),limit)
            destination.write_bytes(raw)
            return "sha256:"+digest(raw)

        f["client"].archive.side_effect = archive
        # Real JSON responses are independent snapshots, not mutable aliases.
        f["client"].json.side_effect = lambda path:copy.deepcopy(f["observations"][path])
        f["source"].update(reused=[], rows=1212,
            receipts=groups(self.source["session"], f["source_head"], "2026-11-18T01:15:00Z", -1),
            coverage_updates=dict.fromkeys(observed,self.source["session"]))
        for name in held:
            for values in f["bundle"]["prices"][name].values():
                values[-1] = None
        # The Source checkpoint itself contains the actual helper's witness.
        f["source"]["reviewed_close_continuation"] = reconciliation.reviewed_continuation(
            f["drive"], lambda path:f["client"].json(path[len(reconciliation.REPO):]),
            control,bootstrap,self.source["session"],lambda:a1_prices.timestamp(run["updated_at"])+timedelta(days=1),
            read_artifact=lambda _aid:reviewed_archive)
        f["put_reviewed"] = put
        f["reviewed_groups"] = groups
        self.seal_reviewed_current_fixture(f)
        f["reads"].clear()
        f["client"].reset_mock()
        return f

    def seal_reviewed_current_fixture(self, f):
        from tools import alpaca_sip_managed_refresh as managed
        control = f["source_control"]
        control_sha = digest(encoded({k:v for k,v in control.items() if k!="approval_reference"}))
        f["source"]["control_sha256"] = control_sha
        grant = dict(control_sha256=control_sha, rights_sha256=control["rights_ref"]["sha256"],
            opening_evidence_sha256=control["opening_evidence_sha256"], expires_at=control["expires_at"],
            private_retention_reviewed=True, historical_sip_reviewed=True, standing_budget_approved=True)
        f["observations"]["/issues/comments/20"] = dict(id=20, author_association="OWNER", user={"type":"User"},
            issue_url="https://api.github.com/repos/"+a1_prices.REPOSITORY+"/issues/448",
            created_at="2026-11-18T00:01:00Z", updated_at="2026-11-18T00:01:00Z",
            body=managed.TAG+encoded(grant).decode())
        self.seal_current_fixture(f)
        self.seal_current_hosted_proof(f,result_changes={"session_coverage":dict(
            execution_scoped=608,current=606,held=0,pending=0,official_nontrading=2)})

    def test_reviewed_current_uses_real_source_review_archives_and_native_prices(self):
        f = self.reviewed_current_fixture()
        result = self.consume_current_fixture(f)
        self.assertTrue(result["current_price_consumer_ack"])
        self.assertEqual(len(f["writes"]),1)
        self.assertEqual(set(result["breadth_symbols"].values()),{604})
        self.assertEqual(result["source_reviewed_nontrading_count"],2)
        self.assertEqual(sum(c.args==("/issues/comments/20",) for c in f["client"].json.call_args_list),2)
        self.assertEqual([c.args[0] for c in f["client"].archive.call_args_list],[902,9,902])
        for field in ("source_admission","native_risk_admitted","historical_pit_certified",
                      "formal_er_approved","a5_approved"):
            self.assertIs(result[field],False)
        self.assertEqual(result["provider_requests"],0)
        public = json.dumps(result)
        for private in (*f["ids"].values(), "fixture-owner", "PRIVATE_SOURCE_MARKER", '"prices"'):
            self.assertNotIn(private,public)

    def test_reviewed_current_validates_recovery_archives_of_managed_parent(self):
        from tests.a1_managed_close_reconciliation_smoke import ManagedCloseTests, cache, close

        fixture = ManagedCloseTests()
        fixture.setUp()
        f = fixture.dec07_continuation_fixture()
        original = f.next_control
        parent_artifact = original["reviewed_close_continuation"]["artifact_id"]
        recovery = f.child["same_session_recovery"]
        failed_artifact = recovery["failed_artifact_id"]
        failed_run = close.decode(fixture.files[recovery["failed_checkpoint"]["file_id"]])["run_id"]
        cutoff = a1_prices.timestamp("2026-12-08T01:05:00Z")
        source = {"updated_at": "2026-12-08T01:00:00Z"}
        control = {"source_session": "2026-12-07"}
        control_sha = close.managed.sha({key: value for key, value in original.items()
                                         if key != "approval_reference"})
        downloads = []

        def archive(artifact_id, destination, limit):
            downloads.append((artifact_id, limit))
            raw = f.archives[artifact_id]
            self.assertLessEqual(len(raw), limit)
            destination.write_bytes(raw)
            return "sha256:" + digest(raw)

        client = Mock()
        client.json.side_effect = lambda path: f.gh(close.REPO + path)
        client.archive.side_effect = archive
        rights = close.managed.rights_and_bootstrap

        def read_rights(source_control, drive):
            # This consumer test uses the next control's already verified bootstrap fixture.
            return f.next_bootstrap if source_control is original else rights(source_control, drive)

        def review():
            return a1_prices.verify_reviewed_current(f.drive, original, source, control,
                                                      client, cutoff, control_sha)

        with (patch.object(close.managed, "expected_sessions", cache(close.managed.expected_sessions)),
              patch.object(close.managed, "rights_and_bootstrap", side_effect=read_rights)):
            self.assertEqual(review()["target_session"], "2026-12-07")
            self.assertEqual(downloads[0], (parent_artifact, a1_prices.MAX_MANAGED_ARCHIVE))
            self.assertIn((failed_artifact, a1_prices.MAX_MANAGED_ARCHIVE), downloads)

            raw = f.archives[failed_artifact]
            with patch.dict(f.archives, {failed_artifact: bytes([raw[0] ^ 1]) + raw[1:]}):
                with self.assertRaisesRegex(close.Refused, "^A1_CLOSE_METER_HASH$"):
                    review()

            listing = f.objects[f"{close.REPO}/actions/runs/{failed_run}/artifacts?per_page=100"]
            nested = listing["artifacts"][0]
            for fields in ({"id": parent_artifact},
                           {"size_in_bytes": a1_prices.MAX_MANAGED_ARCHIVE + 1}):
                with self.subTest(fields=fields), patch.dict(nested, fields):
                    downloads.clear()
                    with self.assertRaisesRegex(close.Refused, "^A1_CLOSE_ORIGINAL_ARTIFACT$"):
                        review()
                    self.assertEqual(downloads, [(parent_artifact, a1_prices.MAX_MANAGED_ARCHIVE)])

    def recovery_fixture(self):
        from tools import alpaca_sip_managed_refresh as managed
        from tools import reconcile_a1_managed_close as reconciliation

        f = self.reviewed_current_fixture()
        terminal = f["source"]
        session = terminal["session"]
        observed = sorted(terminal["coverage_updates"])
        carried, fresh = observed[:524], observed[524:]
        carried_head = "7" * 40
        carried_at, fresh_at = "2026-11-18T00:30:00Z", "2026-11-18T01:15:00Z"
        build_groups = f["reviewed_groups"]
        prior_groups = build_groups(session, carried_head, carried_at, -1, carried)
        for group in prior_groups:
            group.update(raw_archived_by_utc=group["collection_finished_at"],
                         collection_started_at=None, collection_finished_at=None)
        new_groups = build_groups(session, f["source_head"], fresh_at, -1, fresh)
        spec = dict(schema="a1-managed-same-session-recovery-v1", failed_artifact_id=91,
                    failed_artifact_sha256="7"*64, failed_meter_sha256="8"*64,
                    retained_manifest=f["put_reviewed"]([g["objects"] for g in prior_groups]))
        for key in ("failed_control", "failed_reservation", "failed_checkpoint"):
            spec[key] = f["put_reviewed"]({"fixture": key})
        binding = dict(schema=spec["schema"], specification_sha256=managed.sha(spec),
            retained_manifest_sha256=spec["retained_manifest"]["sha256"],
            failed_run=dict(run_id=17, run_attempt=1, source_sha=carried_head),
            recovery_run=dict(run_id=1, run_attempt=1, source_sha=f["source_head"]),
            official_nontrading=2, retained_prices=524, fresh_prices=82, price_rows=1212,
            retained_groups=len(prior_groups), benchmark_session=session)
        terminal.update(same_session_recovery=binding, reused=carried, receipts=prior_groups + new_groups)
        f["source_control"]["same_session_recovery"] = spec

        def seal(*, hosted_binding=binding):
            self.seal_reviewed_current_fixture(f)
            if hasattr(reconciliation, "same_session_spec"):
                # Match the Source OWNER packet used once the recovery verifier is integrated.
                comment = f["observations"]["/issues/comments/20"]
                grant = json.loads(comment["body"].removeprefix(managed.TAG))
                grant["same_session_recovery_sha256"] = managed.sha(spec)
                comment["body"] = managed.TAG+encoded(grant).decode()
            self.seal_current_hosted_proof(f, result_changes={
                "session_coverage": dict(execution_scoped=608, current=606, held=0, pending=0,
                                         official_nontrading=2),
                "same_session_recovery": hosted_binding})

        def verify(drive, gh, control, bootstrap, checkpoint, *, read_artifact):
            # The Source recovery entry point is supplied by its own change.
            # Exercise the real archive verifier for both origins in this adapter test.
            self.assertIs(drive, f["drive"])
            self.assertTrue(bootstrap)
            self.assertEqual(control["same_session_recovery"], spec)
            self.assertEqual(gh("repos/"+a1_prices.REPOSITORY+"/actions/runs/1")["head_sha"], f["source_head"])

            def read(ref):
                return managed.private_bytes(drive, f["ids"]["data"], ref, 2_000_000)

            boundary = f["recovery_group_count"]
            for groups, members, head, start, end in (
                (checkpoint["receipts"][:boundary], carried, carried_head,
                 "2026-11-18T00:00:00Z", "2026-11-18T00:59:00Z"),
                (checkpoint["receipts"][boundary:], fresh, f["source_head"],
                 "2026-11-18T01:00:00Z", checkpoint["completed_at"]),
            ):
                for group in groups:
                    archived = group.get("raw_archived_by_utc")
                    first = a1_prices.timestamp(archived or group["collection_started_at"])
                    last = a1_prices.timestamp(archived or group["collection_finished_at"])
                    if not a1_prices.timestamp(start) <= first <= last <= a1_prices.timestamp(end):
                        raise ValueError("SOURCE_ORIGIN_CLOCK")
                origin = dict(session=session, source_sha=head, receipts=groups, rows=2*len(members),
                              coverage_updates=dict.fromkeys(members, session))
                self.assertEqual(reconciliation.replay_groups(origin, control, read), 2*len(members))
            return checkpoint["same_session_recovery"]

        f.update(recovery_seal=seal, recovery_verifier=verify, recovery_group_count=len(prior_groups),
                 recovery_build_groups=build_groups)
        seal()
        return f

    def test_same_session_recovery_checks_both_origins_and_publishes_bound_ack(self):
        from tools import reconcile_a1_managed_close as reconciliation

        f = self.recovery_fixture()
        with patch.object(reconciliation, "verify_same_session_recovery_receipt",
                          side_effect=f["recovery_verifier"], create=True) as verify:
            result = self.consume_current_fixture(f)
        self.assertEqual(verify.call_count, 2)
        self.assertTrue(result["current_price_consumer_ack"])
        self.assertEqual(set(result["breadth_symbols"].values()), {604})
        self.assertEqual(result["relative_strength_horizons"], [1, 5, 20])
        self.assertEqual(result["source_same_session_recovery_sha256"],
                         digest(encoded(f["source"]["same_session_recovery"])))
        self.assertEqual(len(f["writes"]), 1)

        terminal = f["source"]
        with self.assertRaisesRegex(ValueError, "A4_A1_CHECKPOINT_SCOPE"):
            a1_prices.evaluate(f["bundle"], terminal, self.cutoff-timedelta(days=1), nontrading=("S0", "S1"))
        archive = a1_prices.evaluate(f["bundle"], terminal, self.cutoff+timedelta(days=1), nontrading=("S0", "S1"))
        self.assertEqual(archive["purpose"], "PRIVATE_RESEARCH_ONLY")
        self.assertEqual(archive["benchmark"]["status"], "DELAYED_COMMON_SESSION")
        self.assertNotIn("current_price_consumer_ack", archive)

    def test_same_session_recovery_origin_or_completion_failures_publish_nothing(self):
        from tools import reconcile_a1_managed_close as reconciliation

        for case, reason in (("other_date", "A1_CLOSE_GROUP_SCOPE"),
                             ("duplicate", "A1_CLOSE_GROUP_SCOPE"),
                             ("missing", "A1_CLOSE_PRICE_COVERAGE"),
                             ("late_group", "SOURCE_ORIGIN_CLOCK"),
                             ("hosted_mismatch", "A4_A1_RECOVERY_BINDING"),
                             ("hosted_changed", "A4_A1_RECOVERY_BINDING")):
            with self.subTest(case=case):
                f = self.recovery_fixture()
                groups = f["source"]["receipts"]
                split = f["recovery_group_count"]
                if case == "other_date":
                    members = groups[0]["capture_membership_hint"]["symbols"]
                    stamp = groups[0]["raw_archived_by_utc"]
                    groups[0] = f["recovery_build_groups"](
                        "2026-11-16", "7"*40, stamp, -1, members)[0]
                elif case == "duplicate":
                    groups[1] = groups[0]
                elif case == "missing":
                    del groups[split-1]
                    f["recovery_group_count"] -= 1
                elif case == "late_group":
                    groups[0]["raw_archived_by_utc"] = "2026-11-18T01:00:01Z"
                if case == "hosted_mismatch":
                    f["recovery_seal"](hosted_binding={"failed_run_id": 19})
                else:
                    f["recovery_seal"]()

                def clock():
                    if case == "hosted_changed":
                        f["recovery_seal"](hosted_binding={"failed_run_id": 19})
                    return self.cutoff

                with patch.object(reconciliation, "verify_same_session_recovery_receipt",
                                  side_effect=f["recovery_verifier"], create=True):
                    with self.assertRaisesRegex(ValueError, reason):
                        self.consume_current_fixture(f, clock=clock)
                self.assertEqual(f["writes"], [])

    def test_reviewed_current_actual_helper_failures_publish_nothing(self):
        reasons = {"supplier_tamper":"MANAGED_OBJECT_HASH", "late_lifecycle":"MANAGED_REVIEWED_CLOSE_EXPIRY",
                   "expired_before_publish":"A4_A1_CONTROL_CLOCK", "close_tamper":"A4_A1_REVIEW_GROUP_PRICE_MISMATCH",
                   "supplier_changed_before_publish":"MANAGED_OBJECT_HASH",
                   "source_updated_changed":"A4_A1_RUN_CLOCK", "expired_after_review":"A4_A1_REVIEW_CLOCK"}
        for change in reasons:
            with self.subTest(change=change):
                f = self.reviewed_current_fixture()
                clock = lambda:self.cutoff
                if change=="supplier_tamper":
                    fid=f["supplier_document"]["file_id"]
                    f["files"][fid] = b"X"*len(f["files"][fid])
                elif change=="late_lifecycle":
                    f["target_lifecycle"]["observed_at"] = "2026-11-18T02:05:01Z"
                    f["source_control"]["reviewed_close_continuation"]["target_lifecycle"] = f["put_reviewed"](f["target_lifecycle"])
                    self.seal_reviewed_current_fixture(f)
                elif change=="expired_before_publish":
                    clock = lambda:a1_prices.timestamp(f["control"]["expires_at"])
                elif change=="supplier_changed_before_publish":
                    def clock():
                        fid=f["supplier_document"]["file_id"]
                        f["files"][fid] = b"X"*len(f["files"][fid])
                        return self.cutoff
                elif change=="source_updated_changed":
                    def clock():
                        f["observations"]["/actions/runs/1"]["updated_at"] = "2026-11-18T02:06:00Z"
                        return self.cutoff
                elif change=="expired_after_review":
                    times=[self.cutoff,self.cutoff,a1_prices.timestamp(f["control"]["expires_at"])]
                    clock = lambda:times.pop(0)
                else:
                    f["bundle"]["prices"]["SPY"]["raw_close"][-1] += 1
                    self.seal_reviewed_current_fixture(f)
                with self.assertRaisesRegex(ValueError,reasons[change]):
                    self.consume_current_fixture(f,clock=clock)
                self.assertEqual(f["writes"],[])



    def test_reviewed_parent_archive_limit_stays_bound_to_managed_spec(self):
        from tools import reconcile_a1_managed_close as reconciliation

        legacy_keys = {"artifact_id", "target_session", "target_lifecycle", "request", "completion"}
        managed_keys = {"artifact_id", "artifact_sha256", "target_session", "target_lifecycle",
                        "parent_control", "parent_reservation", "parent_checkpoint"}

        for kind, size, altered, wrong_id, reason in (
            ("managed", 80_248, False, False, None),
            ("managed", 150_000, False, False, None),
            ("managed", 150_001, False, False, "artifact_size_limit"),
            ("legacy", 65_537, False, False, "artifact_size_limit"),
            ("managed", 80_248, True, False, "A4_A1_REVIEW_ARTIFACT_HASH"),
            ("managed", 80_248, False, True, "A4_A1_REVIEW_ARTIFACT_ID"),
        ):
            with self.subTest(kind=kind, size=size, altered=altered, wrong_id=wrong_id):
                fixture = self.reviewed_current_fixture()
                original = fixture["source_control"]
                legacy = original["reviewed_close_continuation"]
                review = fixture["source"]["reviewed_close_continuation"]
                archive = b"A" * size
                if kind == "managed":
                    original["reviewed_close_continuation"] = dict(
                        artifact_id=legacy["artifact_id"],
                        artifact_sha256=digest(b"B" * size) if altered else digest(archive),
                        target_session=legacy["target_session"], target_lifecycle=legacy["target_lifecycle"],
                        parent_control=legacy["request"], parent_reservation=legacy["request"],
                        parent_checkpoint=legacy["completion"],
                    )
                self.seal_reviewed_current_fixture(fixture)
                spec = original["reviewed_close_continuation"]
                calls = []

                # Exercise the adapter before the separately shipped Source parser and ZIP
                # validation. The real parser checks these exact fields on each branch.
                def continuation_spec(value):
                    self.assertEqual(value, spec)
                    self.assertEqual(set(value), managed_keys if kind == "managed" else legacy_keys)
                    return value["target_session"]

                def reviewed_continuation(drive, gh, source_control, bootstrap, session, clock, read_artifact):
                    read_artifact(spec["artifact_id"] + int(wrong_id))
                    return review

                def download(artifact_id, path, limit):
                    if artifact_id == 9:
                        raw = fixture["archive"]
                    else:
                        calls.append((artifact_id, limit))
                        raw = archive
                    if len(raw) > limit:
                        raise ValueError("artifact_size_limit")
                    path.write_bytes(raw)
                    return "sha256:" + digest(raw)

                fixture["client"].archive.side_effect = download
                with patch.object(reconciliation, "continuation_spec", side_effect=continuation_spec), \
                        patch.object(reconciliation, "reviewed_continuation", side_effect=reviewed_continuation):
                    if reason is None:
                        receipt = self.consume_current_fixture(fixture)
                        self.assertTrue(receipt["current_price_consumer_ack"])
                        self.assertEqual(receipt["report_sha256"], digest(fixture["writes"][0]))
                        self.assertEqual(fixture["reads"][-1], fixture["ids"]["report"])
                    else:
                        with self.assertRaisesRegex(ValueError, "^" + reason + "$"):
                            self.consume_current_fixture(fixture)
                        self.assertEqual(fixture["writes"], [])
                limit = 150_000 if kind == "managed" else 65_536
                expected_count = 0 if wrong_id else 2 if reason is None else 1
                self.assertEqual(calls, [(spec["artifact_id"], limit)] * expected_count)

    def test_manual_current_control_ignores_scheduled_reconciliation_scope(self):
        fixture = self.current_fixture()
        fixture["scope"]["reconciled_close"] = {"artifact_id": 123}
        receipt = self.consume_current_fixture(fixture)
        self.assertTrue(receipt["current_price_consumer_ack"])
        self.assertNotIn("reconciliation_sha256", receipt)

    def test_scheduled_reconciliation_authenticates_source_before_counting_suspensions(self):
        from tools import reconcile_a1_managed_close as producer
        f = self.current_fixture()
        b, s = f["bundle"], f["source"]
        day = s["session"]
        for col in b["prices"]["S0"].values():
            col[-1] = None
        s["coverage_updates"].pop("S0")
        s.update(state="BLOCKED", schema="a1-managed-run-checkpoint-v1", source_sha="f"*40,
                 parent_sha256="d"*64, held={"S0":"INACTIVE_OR_UNSUPPORTED_ASSET"}, rows=1214,
                 receipts=[{}])
        cp = digest(encoded(s))
        meter = "e"*64
        audit = dict(schema="a1-close-coverage-lifecycle-audit-v1", status="RESEARCH_RECONCILED_PENDING_PRODUCTION_ADMISSION",
                     source_checkpoint_sha256=cp, source_reservation_sha256=s["parent_sha256"], meter_artifact_sha256=meter,
                     meter_usage={}, source_run_id=1, source_head_sha=s["source_sha"], session=day,
                     lifecycle={"S0":{"state":"OFFICIAL_SUSPENSION_BEFORE_REGULAR_OPEN","session":day,
                                      "closing_bar":None,"issuer_cik":"0000000001",
                                      "evidence":["https://www.sec.gov/Archives/edgar/data/1/000000000000000001/a.htm"]}})
        def ref(payload):
            return dict(file_id="private-"+digest(encoded(payload))[:16], sha256=digest(encoded(payload)),bytes=len(encoded(payload)))
        receipt = dict(schema="a1-managed-close-completion-v1", status="COMPLETE_RESEARCH_ONLY",
                       source_admission=False, pit_verified=False, economic_authority=False, original_state="BLOCKED",
                       session=day, original_head_sha=s["source_sha"], original_run_id=1, original_checkpoint_sha256=cp,
                       code_sha="a"*40, original_reservation_sha256=s["parent_sha256"], lifecycle_audit_sha256=ref(audit)["sha256"],
                       original_meter_artifact_sha256=meter, original_usage={}, official_nontrading_symbols=["S0"],
                       roster_count=608,official_nontrading_count=1,observed_close_count=607,rows=1214,original_groups=1)
        binding=dict(evidence_folder=f["ids"]["analysis"], completion=ref(receipt), lifecycle=ref(audit), artifact_id=9)
        for payload in (receipt, audit):
            fid=ref(payload)["file_id"]
            f["files"][fid]=encoded(payload)
            f["parents"][fid]=binding["evidence_folder"]
        b.update(schema="r1000-private-reconciled-price-replay-input-v1", original_state="BLOCKED",
                 source_close_completion_sha256=binding["completion"]["sha256"],observed_as_of=s["completed_at"],
                 source_admission=False,historical_pit_certified=False)
        scope=dict(checkpoint=ref(s),reconciled_close=binding)
        hosted=dict(receipt,completion_sha256=binding["completion"]["sha256"],receiving_run_id=7,private_readback_verified=True)
        stream=BytesIO()
        with ZipFile(stream,"w") as z:
            z.writestr("receipt.json",encoded(hosted))
        archive=stream.getvalue()
        origin=dict(id=7,head_sha=receipt["code_sha"])
        meta=dict(id=9,expired=False,size_in_bytes=len(archive),digest="sha256:"+digest(archive),
                  name="a1-close-reconciliation-7-1",workflow_run=origin,created_at=s["completed_at"])
        run=dict(origin,head_branch="master",repository={"full_name":a1_prices.REPOSITORY},
                 head_repository={"full_name":a1_prices.REPOSITORY},path=producer.WORKFLOW,event="workflow_dispatch",
                 run_attempt=1,status="completed",conclusion="success",updated_at=s["completed_at"])
        def replay():
            with patch.object(producer,"gh_json",side_effect=[meta,run]), patch.object(producer,"fetch_artifact",return_value=archive):
                return a1_prices.read_reconciled_report(f["drive"],scope,b,s,self.cutoff,False)
        self.assertEqual(replay()["breadth"]["valid_symbols"]["pct_above_ma50"],605)
        for obj,key,bad,reason in [(b,"source_close_completion_sha256","0"*64,"BINDING"),
                                   (run,"updated_at","2030-01-01T00:00:00Z","CLOCK"),
                                   (run,"conclusion","failure","RUN"),(meta,"expired",True,"RUN"),
                                   (meta,"digest","sha256:"+"0"*64,"ARTIFACT")]:
            with self.subTest(reason=reason), patch.dict(obj,{key:bad}), self.assertRaisesRegex(ValueError,"COMPLETION_"+reason):
                replay()
        b["prices"]["S0"]["close"][-1]=10
        with self.assertRaisesRegex(ValueError,"CLOSE_GRID"):
            replay()

    def current_fixture(self):
        """Use real price arithmetic with a private, parent-checking transport."""
        fixture = dict(bundle=copy.deepcopy(self.bundle), source=copy.deepcopy(self.source),
                       files={}, writes=[], reads=[], head="c"*40, source_head="f"*40)
        # The old fixture shares list objects across symbols and price bases.
        # Each adversarial change below must affect only its intended field.
        fixture["bundle"]["prices"] = {ticker: {key: list(values) for key, values in bars.items()}
                                       for ticker, bars in fixture["bundle"]["prices"].items()}
        ids = dict(root="private-root-001", analysis="private-analysis-001",
                   legacy_journal="private-old-journal", journal="private-standing-journal",
                   control="private-current-control", source_control="private-source-control",
                   bundle="private-price-bundle", checkpoint="private-source-checkpoint",
                   report="private-written-report")
        fixture["ids"] = ids
        fixture["scope"] = dict(root_folder=ids["root"], analysis_folder=ids["analysis"],
            source_journal=ids["legacy_journal"], owner_sha256=digest(b"fixture-owner"),
            bundle={}, checkpoint={})
        original = fixture["source_control"] = dict(schema="a1-managed-sip-maintenance-v1",
            repository=a1_prices.REPOSITORY, private_root_folder_id=ids["root"],
            owner_sha256=fixture["scope"]["owner_sha256"], private_noncommercial=True,
            source_admission=False, execution_tickers=sorted(fixture["bundle"]["prices"]),
            journal_folder_id=ids["journal"], not_before="2026-11-17T00:00:00Z",
            expires_at="2026-11-20T00:00:00Z", notes="PRIVATE_SOURCE_MARKER",
            supplier_rights_verified=True, rights_ref={"sha256": "e"*64},
            approval_reference="https://github.com/wscha231/r1000-quant-engine/issues/448#issuecomment-1")
        fixture["source"].update(schema="a1-managed-run-checkpoint-v1", held={},
            control_sha256=digest(encoded({k: v for k, v in original.items() if k != "approval_reference"})),
            source_sha=fixture["source_head"])
        fixture["control"] = dict(schema=a1_prices.CURRENT_CONTROL, purpose="PRIVATE_RESEARCH_ONLY",
            created_at="2026-11-18T09:50:00Z", expires_at="2026-11-18T10:50:00Z",
            source_control={}, bundle={}, checkpoint={}, source_run_id=1,
            source_head_sha=fixture["source_head"], source_session=self.source["session"])
        fixture["inputs"] = dict(a1_price_control_file_id=ids["control"],
            a1_price_control_sha256="", expected_price_head=fixture["head"])
        fixture["parents"] = {ids[name]: ids["root"] for name in
                              ("analysis", "legacy_journal", "journal")}
        fixture["parents"].update({ids[name]: ids["analysis"] for name in
                                  ("control", "source_control", "bundle")})
        fixture["parents"][ids["checkpoint"]] = ids["journal"]
        repository = dict(full_name=a1_prices.REPOSITORY, id=333)
        fixture["observations"] = {
            "/branches/master": dict(protected=True, commit=dict(sha=fixture["head"])),
            "/actions/runs/1": dict(id=1, run_attempt=1, head_sha=fixture["source_head"],
                head_branch="master", repository=repository, head_repository=repository,
                path=".github/workflows/free_data_daily_update.yml", event="workflow_dispatch",
                status="completed", conclusion="success", created_at="2026-11-18T01:00:00Z",
                updated_at="2026-11-18T02:05:00Z"),
            "/actions/runs/12": dict(id=12, run_attempt=1, head_sha=fixture["head"],
                head_branch="master", repository=repository, head_repository=repository,
                path=".github/workflows/daily_crisis_monitor.yml", event="workflow_dispatch",
                status="in_progress", created_at="2026-11-18T09:58:00Z"),
            "/actions/runs/1/attempts/1/jobs?per_page=100": dict(total_count=1, jobs=[
                dict(id=4, name="Managed A1 private OHLCV refresh", run_id=1, run_attempt=1,
                     head_sha=fixture["source_head"], status="completed", conclusion="success")])}
        client = fixture["client"] = Mock()
        client.json.side_effect = lambda path: fixture["observations"][path]

        def archive(artifact_id, destination, limit):
            self.assertEqual(artifact_id, 9)
            raw = fixture["archive"]
            self.assertLessEqual(len(raw), limit)
            destination.write_bytes(raw)
            return "sha256:" + digest(raw)

        client.archive.side_effect = archive
        self.seal_current_fixture(fixture)
        drive = fixture["drive"] = Mock(owner="fixture-owner", root_id=ids["root"])

        def check(name, parent, folder=True):
            if fixture["parents"].get(name) != parent:
                raise ValueError("DRIVE_PARENT")
            if folder != (name in {ids[k] for k in ("analysis", "legacy_journal", "journal")}):
                raise ValueError("DRIVE_TYPE")

        def read(name, limit):
            fixture["reads"].append(name)
            raw = fixture["files"][name]
            if name == ids["report"] and fixture.get("corrupt_report_readback"):
                raw += b"altered"
            if len(raw) > limit:
                raise ValueError("DRIVE_LIMIT")
            return raw

        drive.check.side_effect = check
        drive.read.side_effect = read
        return fixture

    def seal_current_fixture(self, fixture):
        ids, files = fixture["ids"], fixture["files"]
        files[ids["source_control"]] = encoded(fixture["source_control"])
        files[ids["checkpoint"]] = encoded(fixture["source"])
        fixture["bundle"]["a1_checkpoint_sha256"] = digest(files[ids["checkpoint"]])
        files[ids["bundle"]] = encoded(fixture["bundle"])
        for key in ("source_control", "checkpoint", "bundle"):
            raw = files[ids[key]]
            fixture["control"][key] = dict(file_id=ids[key], bytes=len(raw), sha256=digest(raw))
        files[ids["control"]] = encoded(fixture["control"])
        fixture["inputs"]["a1_price_control_sha256"] = digest(files[ids["control"]])
        self.seal_current_hosted_proof(fixture)

    def seal_current_hosted_proof(self, fixture, *, result_changes=None, meter_changes=None):
        checkpoint = fixture["control"]["checkpoint"]["sha256"]
        flags = dict(source_admission=False, pit_verified=False, economic_authority=False)
        result = dict(flags, status="REFRESH_CHECKPOINT_VERIFIED", checkpoint_sha256=checkpoint,
            session=fixture["source"]["session"],
            session_coverage=dict(execution_scoped=608, current=608, held=0, pending=0))
        meter = dict(flags, schema="a1-sip-campaign-meter-v1", run_id=1, run_attempt=1,
            source_sha=fixture["source_head"], managed_control_sha256=fixture["source"]["control_sha256"],
            managed_checkpoint_sha256=checkpoint, finalized=True, status="COMPLETE")
        result.update(result_changes or {})
        meter.update(meter_changes or {})
        stream = BytesIO()
        with ZipFile(stream, "w") as archive:
            archive.writestr("managed_result.json", encoded(result))
            archive.writestr("managed_meter.json", encoded(meter))
        raw = fixture["archive"] = stream.getvalue()
        metadata = dict(id=9, name="a1-managed-ohlcv-1", expired=False, size_in_bytes=len(raw),
            digest="sha256:" + digest(raw), created_at=fixture.get("artifact_at", "2026-11-18T02:01:00Z"),
            workflow_run=dict(id=1, head_sha=fixture["source_head"], head_branch="master",
                              repository_id=333, head_repository_id=333))
        fixture["observations"]["/actions/runs/1/artifacts?per_page=100"] = dict(total_count=1, artifacts=[metadata])
        return metadata

    def consume_current_fixture(self, fixture, *, cutoff=None, clock=None):
        ids = fixture["ids"]

        def persist(drive, parent, raw, suffix):
            self.assertIs(drive, fixture["drive"])
            self.assertEqual((parent, suffix), (ids["analysis"], ".json"))
            fixture["writes"].append(raw)
            fixture["files"][ids["report"]] = raw
            fixture["parents"][ids["report"]] = parent
            return dict(file_id=ids["report"], bytes=len(raw), sha256=digest(raw))

        with patch.object(a1_prices.capture, "persist_object", side_effect=persist):
            return a1_prices.consume_current(fixture["drive"], fixture["scope"], fixture["inputs"],
                fixture["client"], cutoff=cutoff or self.cutoff, run_id="12", attempt="1",
                code_sha=fixture["head"], clock=clock or (lambda: self.cutoff))

    def test_current_manual_event_is_complete_and_bound_to_the_real_runner(self):
        fixture = self.current_fixture()
        inputs = dict(fixture["inputs"], a1_price_check_only=True, ohlc_capture_only=False)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"event.json"
            env = dict(GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_EVENT_PATH=str(path),
                GITHUB_ACTIONS="true", GITHUB_REPOSITORY=a1_prices.REPOSITORY,
                GITHUB_REF="refs/heads/master", GITHUB_RUN_ATTEMPT="1", GITHUB_RUN_ID="12",
                GITHUB_SHA=fixture["head"])
            path.write_bytes(encoded(dict(inputs=inputs)))
            self.assertEqual(a1_prices.manual_inputs(env, fixture["head"]), fixture["inputs"])
            self.assertIsNone(a1_prices.manual_inputs(dict(env, GITHUB_EVENT_NAME="schedule"), fixture["head"]))
            for key, value in (("GITHUB_ACTIONS", "false"), ("GITHUB_REPOSITORY", "someone/else"),
                               ("GITHUB_REF", "refs/heads/topic"), ("GITHUB_RUN_ATTEMPT", "2"),
                               ("GITHUB_RUN_ID", "0"), ("GITHUB_SHA", "d"*40)):
                with self.subTest(env=key), self.assertRaises(ValueError):
                    a1_prices.manual_inputs(dict(env, **{key: value}), fixture["head"])
            for change in ({"a1_price_control_file_id": ""}, {"a1_price_control_sha256": ""},
                           {"expected_price_head": ""}, {"a1_price_check_only": False},
                           {"ohlc_capture_only": True}, {"expected_price_head": "d"*40}):
                path.write_bytes(encoded(dict(inputs=dict(inputs, **change))))
                with self.subTest(inputs=change), self.assertRaises(ValueError):
                    a1_prices.manual_inputs(env, fixture["head"])
            path.write_bytes(encoded(dict(inputs={"a1_price_check_only": True})))
            self.assertIsNone(a1_prices.manual_inputs(env, fixture["head"]))

    def test_current_control_preserves_owner_root_and_original_source_journal(self):
        for target, key, value in (
            ("control", "purpose", "OPERATING"),
            ("control", "source_journal", "arbitrary-journal"),
            ("control", "created_at", "2026-11-18T10:01:00Z"),
            ("control", "expires_at", "2026-11-18T10:00:00Z"),
            ("control", "expires_at", "2026-11-18T10:50:01Z"),
            ("source_control", "private_root_folder_id", "different-root"),
            ("source_control", "owner_sha256", "0"*64),
            ("source_control", "private_noncommercial", False),
            ("source_control", "supplier_rights_verified", False),
            ("source_control", "rights_ref", {"sha256": "bad"}),
            ("source_control", "source_admission", True),
            ("source_control", "expires_at", "2026-11-18T10:00:00Z"),
            ("source_control", "journal_folder_id", "arbitrary-journal"),
        ):
            fixture = self.current_fixture()
            fixture[target][key] = value
            self.seal_current_fixture(fixture)
            with self.subTest(target=target, key=key), self.assertRaises(ValueError):
                self.consume_current_fixture(fixture)
            self.assertEqual(fixture["writes"], [])
        for name in ("control", "source_control"):
            fixture = self.current_fixture()
            fixture["files"][fixture["ids"][name]] += b" "
            with self.subTest(tamper=name), self.assertRaises(ValueError):
                self.consume_current_fixture(fixture)
            self.assertEqual(fixture["writes"], [])
        fixture = self.current_fixture()
        fixture["drive"].owner = "another-owner"
        with self.assertRaisesRegex(ValueError, "A4_A1_OWNER"):
            self.consume_current_fixture(fixture)
        self.assertEqual(fixture["writes"], [])

    def test_current_source_and_receiver_heads_are_distinct_and_readback_is_private(self):
        fixture = self.current_fixture()
        result = self.consume_current_fixture(fixture)
        self.assertNotEqual(fixture["source_head"], fixture["head"])
        self.assertEqual(result["source_code_sha"], fixture["source_head"])
        self.assertEqual(result["code_sha"], fixture["head"])
        self.assertTrue(result["current_price_consumer_ack"])
        self.assertEqual(len(fixture["writes"]), 1)
        self.assertEqual(result["report_sha256"], digest(fixture["writes"][0]))
        self.assertEqual(fixture["reads"][-1], fixture["ids"]["report"])
        self.assertNotIn(fixture["ids"]["legacy_journal"],
                         [call.args[0] for call in fixture["drive"].check.call_args_list])
        self.assertEqual(fixture["scope"]["source_journal"], fixture["ids"]["legacy_journal"])
        for path in ("/branches/master", "/actions/runs/1", "/actions/runs/12"):
            self.assertEqual(sum(c.args == (path,) for c in fixture["client"].json.call_args_list), 2)
        fixture["client"].archive.assert_called_once()
        self.assertEqual(result["source_managed_artifact_sha256"], digest(fixture["archive"]))
        self.assertEqual(result["source_rights_sha256"], "e"*64)
        self.assertEqual(result["source_control_sha256"], fixture["source"]["control_sha256"])
        self.assertEqual(result["source_control_file_sha256"], fixture["control"]["source_control"]["sha256"])
        self.assertNotEqual(result["source_control_sha256"], result["source_control_file_sha256"])
        self.assertEqual(result["source_checkpoint_completed_at"], fixture["source"]["completed_at"])
        public = json.dumps(result)
        for private in (*fixture["ids"].values(), "fixture-owner", "PRIVATE_SOURCE_MARKER",
                        "relative_strength_qqq_vs_spy", '"values"', '"prices"'):
            self.assertNotIn(private, public)
        self.assertEqual(set(result["breadth_symbols"].values()), {606})
        for authority in ("source_admission", "native_risk_admitted", "historical_pit_certified",
                          "formal_er_approved", "a5_approved"):
            self.assertIs(result[authority], False)
        self.assertEqual(result["provider_requests"], 0)

    def test_current_source_and_receiving_run_failures_publish_nothing(self):
        for path, key, value in (
            ("branches/master", "protected", False),
            ("branches/master", "commit", {"sha": "d"*40}),
            ("actions/runs/1", "head_sha", "d"*40),
            ("actions/runs/1", "conclusion", "failure"),
            ("actions/runs/1", "status", "in_progress"),
            ("actions/runs/1", "run_attempt", 2),
            ("actions/runs/1", "path", ".github/workflows/other.yml"),
            ("actions/runs/1", "created_at", "2026-11-16T23:00:00Z"),
            ("actions/runs/1", "updated_at", "2026-11-18T09:51:00Z"),
            ("actions/runs/1", "head_repository", {"full_name": "unrelated/repo"}),
            ("actions/runs/12", "head_sha", "d"*40),
            ("actions/runs/12", "created_at", "2026-11-18T09:49:00Z"),
            ("actions/runs/12", "event", "schedule"),
            ("actions/runs/12", "status", "completed"),
        ):
            fixture = self.current_fixture()
            fixture["observations"]["/" + path][key] = value
            with self.subTest(path=path, key=key), self.assertRaises(ValueError):
                self.consume_current_fixture(fixture)
            self.assertEqual(fixture["writes"], [])

    def test_current_requires_one_verified_complete_managed_artifact(self):
        for mutation in ("skipped", "meter_skip", "partial", "stale", "future", "wrong_hash",
                         "wrong_control", "artifact_hash", "duplicate", "late_artifact"):
            with self.subTest(mutation=mutation):
                patch_result = {
                    "partial": {"session_coverage": dict(execution_scoped=608, current=607, held=1, pending=0)},
                    "stale": {"session": "2026-11-16"},
                    "future": {"session": "2026-11-18"},
                    "wrong_hash": {"checkpoint_sha256": "0"*64},
                }.get(mutation)
                patch_meter = {
                    "meter_skip": {"status": "SKIP_MARKET_WINDOW"},
                    "wrong_control": {"managed_control_sha256": "0"*64},
                }.get(mutation)
                fixture = self.current_fixture()
                artifact = self.seal_current_hosted_proof(
                    fixture, result_changes=patch_result, meter_changes=patch_meter)
                if mutation == "skipped":
                    fixture["observations"]["/actions/runs/1/attempts/1/jobs?per_page=100"]["jobs"][0]["conclusion"] = "skipped"
                elif mutation == "artifact_hash":
                    artifact["digest"] = "sha256:" + "0"*64
                elif mutation == "duplicate":
                    listing = fixture["observations"]["/actions/runs/1/artifacts?per_page=100"]
                    listing.update(total_count=2, artifacts=[artifact, artifact])
                elif mutation == "late_artifact":
                    artifact["created_at"] = "2026-11-18T02:06:00Z"
                with self.assertRaisesRegex(ValueError, "A4_A1_SOURCE_(ARTIFACT|INCOMPLETE)"):
                    self.consume_current_fixture(fixture)
                self.assertEqual(fixture["writes"], [])

    def test_current_checkpoint_must_bind_the_source_run_control_and_cohort(self):
        for key, value in (("schema", "unrelated"), ("control_sha256", "0"*64),
                           ("source_sha", "d"*40), ("run_id", 2),
                           ("held", {"S0": "not_current"}),
                           ("completed_at", "2026-11-18T00:59:00Z"),
                           ("completed_at", "2026-11-18T02:06:00Z")):
            fixture = self.current_fixture()
            fixture["source"][key] = value
            self.seal_current_fixture(fixture)
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.consume_current_fixture(fixture)
            self.assertEqual(fixture["writes"], [])
        fixture = self.current_fixture()
        fixture["source"]["coverage_updates"].pop("S0")
        self.seal_current_fixture(fixture)
        with self.assertRaises(ValueError):
            self.consume_current_fixture(fixture)
        self.assertEqual(fixture["writes"], [])

    def test_current_delayed_snapshot_and_rs_gap_never_publish_a_current_ack(self):
        for kind in ("delayed", "rs_gap"):
            fixture = self.current_fixture()
            cutoff = self.cutoff
            if kind == "delayed":
                cutoff = datetime.fromisoformat("2026-11-19T01:00:00+00:00")
                fixture["control"].update(created_at="2026-11-19T00:50:00Z",
                                          expires_at="2026-11-19T01:50:00Z")
            else:
                fixture["bundle"]["prices"]["QQQ"]["close"][-5] = None
            self.seal_current_fixture(fixture)
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.consume_current_fixture(fixture, cutoff=cutoff, clock=lambda: cutoff)
            self.assertEqual(fixture["writes"], [])

    def test_current_publication_rechecks_expiry_head_and_all_private_input_bytes(self):
        for change in ("expired", "branch", "source_run", "control", "source_control", "bundle", "checkpoint"):
            fixture = self.current_fixture()
            evaluate = a1_prices.evaluate

            def changed_during_calculation(*args, **kwargs):
                report = evaluate(*args, **kwargs)
                if change in ("bundle", "checkpoint"):
                    fixture["files"][fixture["ids"][change]] += b" "
                return report

            def clock():
                if change == "expired":
                    return datetime.fromisoformat("2026-11-18T10:50:00+00:00")
                if change == "branch":
                    fixture["observations"]["/branches/master"]["commit"] = {"sha": "d"*40}
                elif change == "source_run":
                    fixture["observations"]["/actions/runs/1"]["conclusion"] = "failure"
                elif change in ("control", "source_control"):
                    fixture["files"][fixture["ids"][change]] += b" "
                return self.cutoff

            with self.subTest(change=change), patch.object(a1_prices, "evaluate",
                    side_effect=changed_during_calculation), self.assertRaises(ValueError):
                self.consume_current_fixture(fixture, clock=clock)
            self.assertEqual(fixture["writes"], [])
        fixture = self.current_fixture()
        fixture["control"].update(created_at="2026-11-18T22:00:00Z",
                                  expires_at="2026-11-18T22:59:00Z")
        fixture["observations"]["/actions/runs/12"]["created_at"] = "2026-11-18T22:01:00Z"
        self.seal_current_fixture(fixture)
        with self.assertRaisesRegex(ValueError, "A4_A1_NOT_CURRENT"):
            self.consume_current_fixture(fixture,
                cutoff=datetime.fromisoformat("2026-11-18T22:29:00+00:00"),
                clock=lambda: datetime.fromisoformat("2026-11-18T22:31:00+00:00"))
        self.assertEqual(fixture["writes"], [])

    def test_current_report_requires_successful_readback_without_a_second_write(self):
        fixture = self.current_fixture()
        fixture["corrupt_report_readback"] = True
        with self.assertRaises(ValueError):
            self.consume_current_fixture(fixture)
        self.assertEqual(len(fixture["writes"]), 1)
        self.assertEqual(fixture["reads"][-1], fixture["ids"]["report"])

    def test_current_main_preserves_uncertain_write_hash_without_success_or_retry(self):
        import os
        fixture = self.current_fixture()
        attempted = []
        cutoff = self.cutoff

        class FixedTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return cutoff

        def uncertain_write(drive, parent, raw, suffix):
            attempted.append(raw)
            raise OSError("PRIVATE_TRANSPORT_MARKER")

        with tempfile.TemporaryDirectory() as directory:
            receipt = Path(directory)/"receipt.json"
            receipt.write_bytes(encoded(dict(status="OLD_SUCCESS", current_price_consumer_ack=True)))
            env = dict(A4_A1_PRICE_SCOPE=json.dumps(fixture["scope"]), GITHUB_SHA=fixture["head"],
                GITHUB_RUN_ID="12", GITHUB_RUN_ATTEMPT="1", GH_TOKEN="PRIVATE_TOKEN_MARKER")
            with patch.dict(os.environ, env, clear=True), \
                    patch.object(sys, "argv", ["price-monitor", "--receipt", str(receipt)]), \
                    patch.object(a1_prices, "manual_inputs", return_value=fixture["inputs"]), \
                    patch.object(a1_prices.subprocess, "run", side_effect=[
                        Mock(stdout=fixture["head"]+"\n"), Mock(stdout="")]), \
                    patch.object(a1_prices, "OwnerDrive", return_value=fixture["drive"]), \
                    patch.object(a1_prices.monitor, "GitHub", return_value=fixture["client"]), \
                    patch.object(a1_prices, "datetime", FixedTime), \
                    patch.object(a1_prices.capture, "persist_object", side_effect=uncertain_write), \
                    self.assertRaises(SystemExit):
                a1_prices.main()
            public = json.loads(receipt.read_bytes())
        self.assertEqual(len(attempted), 1)
        self.assertEqual(public["status"], "BLOCKED")
        self.assertIs(public["current_price_consumer_ack"], False)
        self.assertEqual(public["phase"], "REPORT_WRITE_STARTED")
        self.assertEqual(public["report_sha256"], digest(attempted[0]))
        self.assertEqual(public["reason_code"], "A4_A1_PRICE_VERIFICATION_BLOCKED")
        self.assertNotIn("PRIVATE_", json.dumps(public))

    def test_current_breadth_needs_real_values_for_the_existing_minimum_cohort(self):
        fixture = self.current_fixture()
        for ticker, bars in fixture["bundle"]["prices"].items():
            if ticker not in a1_prices.BENCHMARKS:
                bars["raw_close"][-1] = None
        self.seal_current_fixture(fixture)
        with self.assertRaises(ValueError):
            self.consume_current_fixture(fixture)
        self.assertEqual(fixture["writes"], [])

    def test_current_scope_rejects_one_missing_benchmark_or_equity_close(self):
        for ticker, field in (("QQQ", "raw_close"), ("SPY", "volume"), ("S0", "close")):
            fixture = self.current_fixture()
            fixture["bundle"]["prices"][ticker][field][-1] = None
            self.seal_current_fixture(fixture)
            with self.subTest(ticker=ticker, field=field), self.assertRaisesRegex(ValueError, "A4_A1_CURRENT_CLOSE_GRID"):
                self.consume_current_fixture(fixture)
            self.assertEqual(fixture["writes"], [])

    def test_current_session_uses_early_close_and_skips_holiday(self):
        for instant, expected in (("2026-11-26T22:30:00Z", "2026-11-25"),
                                  ("2026-11-27T19:29:59Z", "2026-11-25"),
                                  ("2026-11-27T19:30:00Z", "2026-11-27"),
                                  ("2026-11-28T00:30:00Z", "2026-11-27")):
            with self.subTest(instant=instant):
                self.assertEqual(a1_prices.rotation.session_window(a1_prices.timestamp(instant))[0][-1], expected)

    def test_current_workflow_controls_suppress_both_collectors_even_when_conflicting(self):
        import ast
        import re
        import yaml
        workflow = yaml.load((Path(d.__file__).parents[1]/
            '.github/workflows/daily_crisis_monitor.yml').read_text(), Loader=yaml.BaseLoader)
        allowed = (ast.Expression, ast.BoolOp, ast.UnaryOp, ast.Compare, ast.Constant,
                   ast.And, ast.Or, ast.Not, ast.Eq, ast.NotEq, ast.Load)

        def enabled(job, inputs):
            values = {"github.ref_name": "master", "github.event.repository.default_branch": "master",
                      "github.event_name": "workflow_dispatch", "vars.A4_OHLC_CAPTURE_ENABLED": "true",
                      "vars.A4_A1_PRICE_BUNDLE_SHA256": "e"*64}
            values.update({"inputs."+key: value for key, value in inputs.items()})
            expression = workflow["jobs"][job]["if"].strip()[3:-2].strip()
            expression = re.sub(r"\b(?:inputs|vars|github)\.[A-Za-z0-9_.]+",
                                lambda match: repr(values[match.group()]), expression)
            expression = re.sub(r"!(?!=)", " not ", expression).replace("&&", " and ").replace("||", " or ").strip()
            tree = ast.parse(expression, mode="eval")
            self.assertTrue(all(isinstance(node, allowed) for node in ast.walk(tree)))
            return bool(eval(compile(tree, "workflow condition", "eval"), {"__builtins__": {}}, {}))

        defaults = workflow["on"]["workflow_dispatch"]["inputs"]
        base = {name: (item["default"] == "true" if item["type"] == "boolean" else item["default"])
                for name, item in defaults.items()}
        base["ohlc_capture_only"] = True
        self.assertTrue(enabled("ohlc_forward_capture", base))
        self.assertFalse(enabled("vix_source_probe", base))
        for name in a1_prices.CURRENT_INPUTS:
            for price_only in (False, True):
                inputs = dict(base, a1_price_check_only=price_only, **{name: "provided"})
                with self.subTest(field=name, price_only=price_only):
                    self.assertTrue(enabled("a1_price_research", inputs))
                    self.assertFalse(enabled("ohlc_forward_capture", inputs))
                    self.assertFalse(enabled("monitor", inputs))
        for name in ("vix_probe_session", "vix_probe_reference_close", "expected_vix_probe_head"):
            with self.subTest(vix_field=name):
                inputs = dict(base, **{name: "provided", a1_prices.CURRENT_INPUTS[0]: "provided"})
                self.assertTrue(enabled("vix_source_probe", inputs))
                self.assertFalse(enabled("a1_price_research", inputs))
                self.assertFalse(enabled("ohlc_forward_capture", inputs))
                self.assertFalse(enabled("monitor", inputs))

    def test_fixed_cohort_and_benchmark_lag_do_not_change_normal_report(self):
        actual = a1_prices.evaluate(self.bundle, self.source, self.cutoff, verify_lag=True)
        self.assertEqual(set(actual["breadth"]["valid_symbols"].values()), {606})
        self.assertEqual(actual["breadth"]["values"]["pct_above_ma50"], .5)
        self.assertEqual(actual["benchmark"]["common_sessions_in_window"], 22)
        self.assertEqual(actual["benchmark"]["lag_sessions"], {"SPY": 0, "QQQ": 0})
        self.assertTrue(all(value < 0 for value in actual["benchmark"]["relative_strength_qqq_vs_spy"].values()))
        self.assertEqual(actual["isolated_lag_check"]["common_session"], "2026-11-16")
        self.assertEqual(actual["isolated_lag_check"]["lag_sessions"], {"SPY": 0, "QQQ": 1})
        self.assertEqual(actual["benchmark"]["common_session"], "2026-11-17")

    def test_stale_snapshot_and_price_hole_never_look_current(self):
        cutoff = datetime.fromisoformat("2026-11-19T01:00:00+00:00")
        actual = a1_prices.evaluate(self.bundle, self.source, cutoff)
        self.assertEqual(actual["breadth"]["status"], "DELAYED")
        self.assertEqual(actual["benchmark"]["status"], "DELAYED_COMMON_SESSION")
        self.assertEqual(actual["benchmark"]["lag_sessions"], {"SPY": 1, "QQQ": 1})
        changed = copy.deepcopy(self.bundle)
        changed["prices"]["QQQ"]["close"][-5] = None
        result = a1_prices.evaluate(changed, self.source, cutoff)
        self.assertTrue(all(value is None for value in result["benchmark"]["relative_strength_qqq_vs_spy"].values()))

    def test_breadth_scope_keeps_its_own_checkpoint_and_session(self):
        prices = {key: value for key, value in self.bundle["prices"].items()
                  if key not in a1_prices.BENCHMARKS}
        source = dict(self.source, coverage_updates=dict.fromkeys(prices, self.source["session"]))
        checkpoint = encoded(source)
        bundle = dict(self.bundle, schema=a1_prices.BREADTH_BUNDLE, prices=prices,
                      a1_checkpoint_sha256=digest(checkpoint))
        body = encoded(bundle)
        files = {"checkpoint": checkpoint, "bundle": body}

        def reference(name):
            return dict(file_id=name, sha256=digest(files[name]), bytes=len(files[name]))

        drive = Mock(owner="owner", root_id="root")
        drive.read.side_effect = lambda name, _: files[name]
        scope = dict(analysis_folder="analysis", source_journal="journal", owner_sha256=digest(b"owner"),
                     bundle=reference("bundle"), checkpoint=reference("checkpoint"))
        def persist(_, folder, raw, extension):
            self.assertEqual((folder, extension), ("analysis", ".json"))
            files["report"] = raw
            return reference("report")

        with patch.object(a1_prices.capture, "persist_object", side_effect=persist):
            receipt = a1_prices.run(drive, scope, digest(body), cutoff=self.cutoff,
                                    run_id="12", attempt="1", code_sha="c"*40, verify_lag=True)
        report = json.loads(files["report"])
        self.assertEqual(receipt["schema"], "a4-a1-breadth-receipt-v1")
        self.assertEqual(receipt["report_sha256"], digest(files["report"]))
        self.assertEqual(receipt["breadth_session"], receipt["expected_session"])
        self.assertEqual(receipt["lag_sessions"], 0)
        self.assertTrue(receipt["coverage_ready"])
        self.assertIsNone(receipt["benchmark"])
        self.assertFalse(report["native_risk_admitted"])
        self.assertEqual(report["breadth"]["values"]["pct_above_ma50"], .5)
        self.assertNotIn("isolated_lag_check", report)

        delayed = a1_prices.evaluate(bundle, source, datetime.fromisoformat("2026-11-19T01:00:00+00:00"))
        self.assertEqual(delayed["breadth"]["lag_sessions"], 1)
        self.assertEqual(delayed["breadth"]["status"], "DELAYED")
        with self.assertRaisesRegex(ValueError, "A4_A1_CHECKPOINT_SCOPE"):
            a1_prices.evaluate(bundle, self.source, self.cutoff)
        mixed = dict(prices)
        mixed["QQQ"] = mixed.pop("S0")
        with self.assertRaisesRegex(ValueError, "A4_A1_COHORT_OR_SESSIONS"):
            a1_prices.frames(dict(bundle, prices=mixed))
        missing = dict(prices, S0=dict(prices["S0"], raw_close=prices["S0"]["raw_close"][:-1] + [None]))
        with self.assertRaisesRegex(ValueError, "A4_A1_BREADTH_LATEST_MISSING"):
            a1_prices.frames(dict(bundle, prices=missing))

    def test_remote_write_readback_and_metadata_projection(self):
        paths = {"source_file": encoded(self.source)}
        self.bundle["a1_checkpoint_sha256"] = digest(paths["source_file"])
        self.addCleanup(self.bundle.__setitem__, "a1_checkpoint_sha256", "a"*64)
        paths["input_file"] = encoded(self.bundle)
        def ref(name):
            return dict(file_id=name, sha256=digest(paths[name]), bytes=len(paths[name]))
        drive = Mock(owner="owner", root_id="root")
        drive.read.side_effect = lambda name, _: paths[name]
        scope = dict(analysis_folder="analysis", source_journal="journal", owner_sha256=digest(b"owner"),
                     bundle=ref("input_file"), checkpoint=ref("source_file"))
        def persist(_, folder, raw, extension):
            self.assertEqual((folder, extension), ("analysis", ".json"))
            paths["private_report"] = raw
            return ref("private_report")
        with patch.object(a1_prices.capture, "persist_object", side_effect=persist):
            result = a1_prices.run(drive, scope, scope["bundle"]["sha256"], cutoff=self.cutoff,
                                   run_id="10", attempt="1", code_sha="e"*40)
        self.assertEqual(result["report_sha256"], digest(paths["private_report"]))
        self.assertEqual(sorted(result["relative_strength_horizons"]), [1, 5, 20])
        self.assertNotIn("pct_above_ma50", result["benchmark"])
        self.assertNotIn("relative_strength_qqq_vs_spy", result["benchmark"])
        paths["source_file"] += b" "
        with patch.object(a1_prices.capture, "persist_object") as blocked:
            with self.assertRaisesRegex(ValueError, "A4_A1_HASH"):
                a1_prices.run(drive, scope, scope["bundle"]["sha256"], cutoff=self.cutoff,
                              run_id="10", attempt="1", code_sha="e"*40)
        blocked.assert_not_called()


class OHLCForwardTests(unittest.TestCase):
    def setUp(self):
        self.now = ohlc.utc('2026-11-20T22:30:00Z')
        self.sessions = ohlc.session_window(self.now)
        self.symbols = {'SPY':'fixture-spy', 'QQQ':'fixture-qqq'}
        self.latest = next(reversed(self.sessions))

    def test_scheduled_retry_skips_before_provider_or_private_drive(self):
        from tempfile import TemporaryDirectory
        import os
        with TemporaryDirectory() as directory:
            target = Path(directory) / 'receipt.json'
            args = ['capture', '--receipt', str(target), '--scheduled-run-created-at', self.now.isoformat(),
                    '--scheduled-run-index', str(Path(directory) / 'runs.json')]
            with patch.object(sys, 'argv', args), patch.dict(os.environ, GITHUB_RUN_ATTEMPT='2'), \
                    patch.object(ohlc, 'capture') as capture:
                ohlc.main()
            capture.assert_not_called()
            self.assertEqual(json.loads(target.read_text())['status'], 'SKIPPED_SCHEDULED_RETRY')

    def test_refusals_publish_safe_diagnostics_without_writing_private_data(self):
        import os
        from tempfile import TemporaryDirectory

        scope = dict(root_folder='owner-root', capture_folder='owner-folder', rights={})
        cases = (
            ('DRIVE_OPEN', ohlc.Refused('PERMISSION'), None, 'PERMISSION'),
            ('PROVIDER_FETCH', None, ohlc.Refused('PERMISSION'), 'PERMISSION'),
            ('DRIVE_OPEN', OSError('credential-bearing diagnostic'), None, 'A4_OHLC_CAPTURE_BLOCKED'),
        )
        for stage, drive_error, fetch_error, reason in cases:
            with self.subTest(stage=stage, reason=reason), TemporaryDirectory() as directory:
                target = Path(directory) / 'receipt.json'
                with patch.object(sys, 'argv', ['capture', '--receipt', str(target)]), \
                        patch.dict(os.environ, A4_OHLC_API_KEY='private-key',
                                   A4_OHLC_SCOPE=json.dumps(scope), GITHUB_RUN_ID='123',
                                   GITHUB_RUN_ATTEMPT='1', GITHUB_SHA='a'*40), \
                        patch.object(ohlc, 'datetime') as clock, \
                        patch.object(ohlc, 'OwnerDrive', side_effect=drive_error) as owner_drive, \
                        patch.object(ohlc, 'read_ref'), patch.object(ohlc, 'http', side_effect=fetch_error) as fetch, \
                        patch.object(ohlc.private, 'persist_object') as persist:
                    clock.now.return_value = self.now
                    owner_drive.return_value.root_id = scope['root_folder']
                    with self.assertRaises(SystemExit) as blocked:
                        ohlc.main()
                self.assertEqual(blocked.exception.code, reason)
                self.assertEqual(json.loads(target.read_bytes()), {
                    'schema': 'a4-ohlc-public-receipt-v1', 'status': 'BLOCKED_CAPTURE',
                    'stage': stage, 'reason': reason, 'expected_session': self.latest,
                })
                self.assertEqual(fetch.call_count, int(fetch_error is not None))
                persist.assert_not_called()

    def test_distinct_run_ids_and_incomplete_indexes_cannot_replay_one_slot(self):
        created = ohlc.utc('2026-11-24T06:12:25Z')
        row = {'id': 11, 'created_at': created.isoformat()}
        previous = {'id': 10, 'created_at': '2026-11-22T23:15:00Z'}
        self.assertTrue(ohlc.unique_scheduled_run({'total_count': 2, 'runs': [row, previous]}, 11, created))
        duplicate = {'id': 12, 'created_at': '2026-11-23T22:31:00Z'}
        self.assertFalse(ohlc.unique_scheduled_run({'total_count': 2, 'runs': [row, duplicate]}, 11, created))
        for count, rows in [(2,[row]), (1,[previous]), (2,[row,row])]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                ohlc.unique_scheduled_run({'total_count':count,'runs':rows}, 11, created)

    def test_scheduled_slot_survives_midnight_but_expires_before_next_session(self):
        cases = (
            ('2026-11-24T06:12:25Z', '2026-11-24T06:50:27Z', '2026-11-23'),
            ('2026-07-10T22:31:00Z', '2026-07-11T07:30:00Z', '2026-07-10'),
            ('2026-11-28T05:15:00Z', '2026-11-28T06:00:00Z', '2026-11-27'),
            ('2026-11-26T22:31:00Z', '2026-11-27T06:00:00Z', None),
            ('2026-11-22T22:31:00Z', '2026-11-23T06:00:00Z', None),
            ('2026-11-24T06:12:25Z', '2026-11-24T10:30:01Z', None),
            ('2026-11-24T06:12:25Z', '2026-11-25T06:50:00Z', None),
            ('2026-11-24T06:12:25Z', '2026-11-24T06:10:00Z', None),
        )
        for created, actual, expected in cases:
            with self.subTest(created=created, actual=actual):
                sessions = ohlc.session_window(ohlc.utc(actual), scheduled_run_created_at=created)
                self.assertEqual(next(reversed(sessions), None), expected)
                if expected:
                    query = ohlc.query_for(sessions, ohlc.utc(actual))
                    self.assertEqual(query['to'], expected)
                    self.assertEqual(ohlc.utc(query['as_of']), ohlc.utc(actual))

    def row(self, symbol, date, minute=5, *, close='100.0'):
        mic = 'ARCX' if symbol == 'SPY' else 'XNAS'
        return dict(symbol=f'{mic}:{symbol}', date=date, currency_code='USD', adjustment='raw',
                    exchange_mic=mic,
                    instrument_id=self.symbols[symbol], revision_id=symbol+'-'+date+'-'+str(minute),
                    published_at=(self.sessions[date]+timedelta(minutes=minute)).isoformat(),close=close)

    def raw(self, rows, **meta):
        return encoded(dict(data=rows, meta=dict(as_of=self.now.isoformat(), errors=[], **meta)))

    def test_scope_calendar_and_clock(self):
        self.assertEqual(self.latest, '2026-11-20')
        self.assertEqual(len(self.sessions),5)
        for quiet in ('2026-11-20T20:58:00Z','2026-11-21T22:30:00Z','2026-11-26T22:30:00Z'):
            self.assertEqual(ohlc.session_window(ohlc.utc(quiet)), {})
        early = ohlc.session_window(ohlc.utc('2026-11-27T18:01:00Z'))
        self.assertEqual(early['2026-11-27'],ohlc.utc('2026-11-27T18:00:00Z'))
        sample = self.row('SPY', self.latest)
        for row in (dict(sample, exchange_mic='XNYS'), dict(sample, symbol='XNYS:SPY'),
                    dict(sample, symbol=':SPY'), dict(sample, adjustment='total_return'),
                    dict(sample, published_at='2026-11-20T20:57:00Z'),
                    dict(sample, published_at='2026-11-20T22:31:00Z')):
            with self.assertRaises(ValueError):
                ohlc.validate_response(self.raw([row]), self.sessions, self.now)
        bare = dict(sample, symbol='SPY')
        normalized, _ = ohlc.validate_response(self.raw([bare]), self.sessions, self.now)
        self.assertIn(self.latest, normalized['SPY'])
        with self.assertRaisesRegex(ValueError,'REPLY_SCOPE'):
            ohlc.validate_response(self.raw([sample], next_cursor='opaque'), self.sessions,self.now)
        with self.assertRaisesRegex(ValueError,'CONFLICTING_PUBLICATION'):
            ohlc.validate_response(self.raw([sample,dict(sample,revision_id='another')]),
                                   self.sessions,self.now)

    def test_one_side_delayed_and_corrections_retained_in_owner_only_readback(self):
        old = list(self.sessions)[-2]
        raw = self.raw([self.row('SPY',self.latest,20,close='101'),self.row('SPY',self.latest),
                        self.row('SPY',old),self.row('QQQ',old)])
        objects = {'license-fixture': b'test only'}
        drive = Mock(root_id='owner-root', owner='owner-fixture')
        drive.read.side_effect = lambda key, limit: objects[key]
        scope = dict(root_folder=drive.root_id, capture_folder='owner-folder',
                     rights=dict(file_id='license-fixture', bytes=9, sha256=digest(b'test only')))
        def persist(_drive, folder, body, suffix):
            self.assertEqual(folder, scope['capture_folder'])
            key = digest(body)
            objects[key] = body
            return dict(file_id=key, bytes=len(body), sha256=key)
        provider=Mock(return_value=raw)
        with patch.object(ohlc.private, 'persist_object', side_effect=persist):
            result=ohlc.capture(drive,scope,self.sessions,key='test-key',cutoff=self.now,read_clock=lambda:self.now,
                                provider=provider,run_id='1',attempt='1',code_sha='1'*40)
        provider.assert_called_once()
        self.assertEqual(provider.call_args.args[0]['revisions'],'all')
        self.assertEqual(result['common_session'],old)
        self.assertEqual(result['data_status'],'ONE_SIDE_DELAYED')
        self.assertEqual(result['lagging_symbols'],['QQQ'])
        self.assertEqual(result['lag_sessions'],{'SPY':0,'QQQ':1})
        self.assertEqual(result['latest_session_by_symbol'],{'SPY':self.latest, 'QQQ':old})
        manifest=json.loads(objects[result['manifest_sha256']])
        revisions=manifest['revisions']['SPY'][self.latest]
        self.assertEqual([r['close'] for r in revisions], ['100.0','101'])
        self.assertEqual(result['first_close_published_by_symbol']['SPY'],revisions[0]['published_at'])
        self.assertFalse(manifest['learning_admitted'])
        self.assertEqual(manifest['return_basis'],'RAW_AS_TRADED_USD')
        self.assertNotIn('"101"', json.dumps(result))
        self.assertNotIn('revisions', result)
        self.assertNotIn('file_id', result)


if __name__=='__main__':unittest.main()
