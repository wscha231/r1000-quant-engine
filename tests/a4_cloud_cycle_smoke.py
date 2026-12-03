"""Cloud recovery boundaries, invalid input attempts and hosted workflow wiring."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import shutil
from datetime import timedelta
from argparse import Namespace
from unittest.mock import patch

import yaml

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools import run_a4_research_cycle as cycle
from tools import a4_macro_learning as learning
from tools import a4_daily_direction as direction
from tools import a4_public_receipts as public
from tools.macro_history_sources import encoded,digest
from tests.a4_macro_learning_smoke import fixture

NOW="2026-11-07T10:00:00Z"


class CloudTests(unittest.TestCase):
    def test_private_research_diagnostic_is_bound_to_daily_report_without_authority(self):
        from tools import run_daily_crisis_monitor as monitor
        from tools import daily_crisis_report_clock as clock

        now = "2026-12-03T19:00:00Z"
        date = "2026-12-02"
        report = dict(schema="a4-private-realized-risk-research-v1", scope="PRIVATE_RESEARCH_ONLY",
            status="RETROSPECTIVE_PARTIAL_RESEARCH_ONLY", market_session=date,
            decision_cutoff_utc="2026-12-02T21:15:00Z",
            retrospective=dict(price_reconstructed_as_of_utc="2026-12-03T06:47:56Z",
                reference_ofr=dict(original_r1000_read_utc="2026-12-03T11:12:03Z",
                    observation_date="2026-11-30", lag_vs_target_nyse_sessions=2,
                    market_cutoff_eligible=False, credit_index_points=-0.7, funding_index_points=-0.1,
                    official_sha256="a"*64)),
            price_audit=dict(benchmark_common_session=date, benchmark_lag_sessions=dict(SPY=0, QQQ=0),
                price_basis="ALPACA_SIP_SPLIT_ADJUSTED_USD", vol20_over_vol63_gt_one=dict(numerator=454, denominator=604),
                SPY=dict(rv20=.32, valid_returns_20=20, rv63=.2, valid_returns_63=63),
                QQQ=dict(rv20=.48, valid_returns_20=20, rv63=None, valid_returns_63=31)),
            identities=dict(price_bundle=dict(sha256="b"*64)),
            operational=dict(native_axes_admitted=False, historical_pit_certified=False,
                             model_fit=False, a5_policy_input=False))
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root/"diagnostic.json"
            history = root/"state_history.json"
            history.write_bytes(b"{}\n")
            args = Namespace(latest_run=root, output_dir=root/"daily_crisis_monitor",
                history=history, long_crisis_features=root/"missing.parquet",
                long_crisis_thresholds=root/"missing.json", update_history=True,
                market_analysis_request=root/"missing.json", market_analysis_root=None,
                market_analysis_upstream_blocked=True, private_research_diagnostic=source)
            source.write_bytes(encoded(report))
            args.expected_private_research_diagnostic_sha256 = digest(source.read_bytes())
            with patch.object(clock, "trusted_now", return_value=clock.stamp(now)):
                result = monitor.build_monitor(args)
            context = result["a4_research_diagnostic"]
            self.assertEqual(context["status"], "ATTACHED_RETROSPECTIVE_RESEARCH")
            self.assertEqual(context["annualized_realized_volatility"]["QQQ"]["63"],
                             dict(value=None, required_returns=63, valid_returns=31))
            self.assertFalse(context["ofr"]["used_at_original_cutoff"])
            self.assertEqual(result["market_analysis"]["status"], "DATA_BLOCKED")
            self.assertEqual(result["data_health"], "DATA_BLOCKED")
            self.assertEqual(result["paper_action_candidates"], [])
            self.assertEqual(history.read_bytes(), b"{}\n")
            summary = json.loads((args.output_dir/"summary.json").read_bytes())
            markdown = (args.output_dir/"crisis_action_status.md").read_bytes()
            self.assertEqual(markdown, monitor.render_report(summary).encode())
            self.assertIn(b"Missing (31/63)", markdown)
            variants = [
                ("2026-12-04T19:00:00Z", report, args.expected_private_research_diagnostic_sha256),
                (now, {**report, "scope":"PORTFOLIO"}, args.expected_private_research_diagnostic_sha256),
                (now, {**report, "retrospective":{**report["retrospective"],
                    "price_reconstructed_as_of_utc":"2026-12-04T06:47:56Z"}}, None),
                (now, {**report, "operational":{**report["operational"], "a5_policy_input":True}}, None),
            ]
            for when, packet, pin in variants:
                source.write_bytes(encoded(packet))
                args.expected_private_research_diagnostic_sha256 = pin or digest(source.read_bytes())
                with self.subTest(when=when, packet=packet), patch.object(clock, "trusted_now", return_value=clock.stamp(when)):
                    result = monitor.build_monitor(args)
                    blocked = result["a4_research_diagnostic"]
                    self.assertEqual(blocked["status"], "BLOCKED")
                    self.assertNotIn("annualized_realized_volatility", blocked)
                    self.assertEqual(result["market_analysis"]["status"], "DATA_BLOCKED")

    def test_reviewed_direction_policy_routes_only_to_a4_journal(self):
        payload=dict(cutoff=NOW, sessions=[dict(session=cycle.market.current_session(NOW))])
        policy=dict(available_at='2026-11-06T00:00:00Z', expires_at='2026-11-08T00:00:00Z',
                    daily_direction_protocol_sha256=digest(encoded(direction.specification())))
        receipt=dict(checkpoint_sha256='a'*64, current_forecasts=6, summary=[])
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            args=dict(input_root=root/'inputs', state_root=root/'state',cutoff=NOW)
            with patch.object(cycle,'load_learning',return_value=(payload,policy,None)), \
                 patch.object(direction,'prepare',return_value={}) as prepare, \
                 patch.object(direction,'daily_journal',return_value=receipt) as journal, \
                 patch.object(learning,'fit_trial',side_effect=AssertionError('legacy training ran')):
                result=cycle.run_cycle(**args,output_dir=root/'a4',scope='A4_ONLY')
                blocked=cycle.run_cycle(**args,output_dir=root/'combined',scope='A4_A5')
            self.assertEqual(result['daily_direction_journal'],receipt)
            self.assertEqual(result['quantitative_outlook_status'],'FROZEN_DAILY_RESEARCH')
            self.assertFalse(result['a5_executed'])
            self.assertNotIn('daily_direction_journal',blocked)
            self.assertEqual(blocked['quantitative_outlook_status'],'BLOCKED')
            prepare.assert_called_once()
            journal.assert_called_once_with({},root/'state')

    def test_public_receipts_hash_current_files_without_copying_private_financial_content(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);originals={}
            sentinel=b'PRIVATE_FINANCIAL_SENTINEL_9876.54321'
            for group,(directory,names) in public.FILES.items():
                for name in names:
                    path=root/directory.format(attempt='123-1')/name
                    path.parent.mkdir(parents=True,exist_ok=True)
                    raw=sentinel+b' '+group.encode()+b' '+name.encode()
                    path.write_bytes(raw);originals[path]=raw
                (path.parent/'prices.csv').write_bytes(sentinel)
            kwargs=dict(attempt='123-1',code_sha='a'*40,outcomes={key:'failure' for key in public.FILES},
                        restore='success',persist='failure')
            first=public.write(root,**kwargs);second=public.write(root,**kwargs)
            self.assertEqual(first,second)
            for group,value in first.items():
                body=(root/'a4_public_receipts/123-1'/(group+'.json')).read_bytes()
                self.assertNotIn(sentinel,body);self.assertNotIn(b'9876.54321',body)
                self.assertEqual(set(value),{'schema','category','attempt','code_sha','source_step_outcome',
                    'restore_step_outcome','persist_step_outcome','private_file_count','private_files',
                    'financial_payload_included','semantic_validation'})
                self.assertFalse(value['financial_payload_included'])
                for item in value['private_files']:
                    self.assertEqual(set(item),{'name','sha256','bytes'})
                    path=root/public.FILES[group][0].format(attempt='123-1')/item['name']
                    self.assertEqual(item['sha256'],digest(originals[path]))
                    self.assertEqual(item['bytes'],len(originals[path]))
            self.assertTrue(all(path.read_bytes()==raw for path,raw in originals.items()))

    def test_public_receipts_skip_old_outputs_and_reject_untrusted_status_or_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);old=root/'daily_crisis_monitor/summary.json'
            old.parent.mkdir();old.write_bytes(b'OLD_PRIVATE_PRICE')
            kwargs=dict(attempt='123-1',code_sha='a'*40,outcomes={key:'skipped' for key in public.FILES})
            with patch.object(public,'regular_hash',side_effect=AssertionError('old output read')):
                result=public.build(root,**kwargs)
            self.assertTrue(all(row['private_file_count']==0 for row in result.values()))
            for field,value in [('attempt','../../outside'),('code_sha','private-price'),('restore','PRIVATE_PRICE')]:
                with self.subTest(field=field),self.assertRaisesRegex(ValueError,'PUBLIC_METADATA_INVALID'):
                    public.build(root,**{**kwargs,field:value})
            with self.assertRaisesRegex(ValueError,'PUBLIC_METADATA_INVALID'):
                public.build(root,**{**kwargs,'outcomes':{**kwargs['outcomes'],'daily':'PRIVATE_PRICE'}})

    def test_public_receipts_refuse_oversize_links_and_conflicting_destination_before_write(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=root/'daily_crisis_monitor/summary.json'
            source.parent.mkdir();source.write_bytes(b'PRIVATE_CONTENT')
            kwargs=dict(attempt='123-1',code_sha='a'*40,outcomes={key:'success' for key in public.FILES})
            with patch.object(public,'MAX_FILE_BYTES',5),self.assertRaisesRegex(ValueError,'PUBLIC_METADATA_INVALID'):
                public.write(root,**kwargs)
            self.assertFalse((root/'a4_public_receipts').exists())
            with patch.object(Path,'is_symlink',return_value=True),self.assertRaisesRegex(ValueError,'PUBLIC_METADATA_INVALID'):
                public.write(root,**kwargs)
            dest=root/'a4_public_receipts/123-1';dest.mkdir(parents=True)
            (dest/'daily.json').write_bytes(b'UNRELATED_EXISTING_BYTES')
            with self.assertRaisesRegex(ValueError,'PUBLIC_METADATA_INVALID'):
                public.write(root,**kwargs)
            self.assertEqual(list(dest.iterdir()),[dest/'daily.json'])
            self.assertEqual((dest/'daily.json').read_bytes(),b'UNRELATED_EXISTING_BYTES')
            self.assertEqual(source.read_bytes(),b'PRIVATE_CONTENT')

    def test_hosted_public_uploads_are_metadata_only_and_legacy_stdout_stays_private(self):
        steps=self.hosted_steps()
        uploads=[step for step in steps if str(step.get('uses','')).startswith('actions/upload-artifact@')]
        self.assertEqual(len(uploads),6)
        for step in uploads:
            self.assertTrue(step['with']['path'].startswith('outputs/a4_public_receipts/'))
            self.assertTrue(step['with']['path'].endswith('.json'))
            self.assertNotIn('*',step['with']['path'])
            self.assertIn("steps.a4_public_receipts.outcome == 'success'",step['if'])
        generate=next(s for s in steps if s.get('id')=='a4_public_receipts')
        self.assertEqual(generate['if'],'always()')
        self.assertFalse(generate.get('continue-on-error',False))
        legacy=next(s for s in steps if s.get('id')=='daily_crisis')
        script=re.sub(r'\$\{\{\s*github.run_id\s*\}\}','123',legacy['run'])
        script=re.sub(r'\$\{\{\s*github.run_attempt\s*\}\}','1',script)
        prefix='python() { echo PRIVATE_STDOUT_9876; echo PRIVATE_STDERR_5432 >&2; return "$FIXTURE_EXIT"; }\n'
        for code in (0,2):
            with self.subTest(code=code),tempfile.TemporaryDirectory() as folder:
                path=Path(folder)/'legacy.sh';path.write_text(prefix+script,encoding='utf-8',newline='\n')
                result=subprocess.run([self.shell_binary(),'-e',path.as_posix()],cwd=folder,
                    env={**os.environ,'FIXTURE_EXIT':str(code)},capture_output=True,text=True,timeout=20)
                self.assertEqual(result.returncode,code)
                self.assertNotIn('PRIVATE_STDOUT',result.stdout);self.assertNotIn('PRIVATE_STDERR',result.stderr)
                private=(Path(folder)/'outputs/daily_crisis_monitor/console-123-1.log').read_text()
                self.assertIn('PRIVATE_STDOUT_9876',private);self.assertIn('PRIVATE_STDERR_5432',private)

    def shell_binary(self):
        git_bash=Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Git/bin/bash.exe'
        binary=str(git_bash) if os.name=='nt' and git_bash.is_file() else shutil.which('bash')
        self.assertIsNotNone(binary,'Bash is required for the hosted shell regressions')
        return binary

    def test_failed_current_preparation_runs_a_fresh_blocked_diagnostic(self):
        step=next(s for s in self.hosted_steps() if s.get('id')=='daily_crisis')
        script=re.sub(r'\$\{\{\s*github.run_id\s*\}\}','123',step['run'])
        script=re.sub(r'\$\{\{\s*github.run_attempt\s*\}\}','1',script)
        prefix='python() { printf "%s\\n" "$@" > invoked-args.txt; return 2; }\n'
        cases=[({},False,'outputs/market_analysis_inputs'),
            (dict(NATIVE_REQUIRED='true',NATIVE_OUTCOME='failure',A4_NATIVE_INPUT_ROOT='attempt/native'),True,'attempt/native'),
            (dict(NATIVE_REQUIRED='true',NATIVE_OUTCOME='skipped',A4_NATIVE_INPUT_ROOT='attempt/native'),True,'attempt/native'),
            (dict(PRIMARY_REQUIRED='true',PRIMARY_OUTCOME='failure',A4_INPUT_ROOT='attempt/primary'),True,'attempt/primary'),
            (dict(PRIMARY_REQUIRED='true',PRIMARY_OUTCOME='success',DATA_CENTER_OUTCOME='failure',A4_INPUT_ROOT='attempt/center'),True,'attempt/center'),
            (dict(NATIVE_REQUIRED='true',NATIVE_OUTCOME='success',PRIMARY_REQUIRED='true',
                  PRIMARY_OUTCOME='success',DATA_CENTER_OUTCOME='success',A4_INPUT_ROOT='attempt/center'),False,'attempt/center')]
        for fields,blocked,expected_root in cases:
            with self.subTest(fields=fields),tempfile.TemporaryDirectory() as folder:
                root=Path(folder);reports=root/'outputs/daily_crisis_monitor';reports.mkdir(parents=True)
                for name in ('summary.json','crisis_action_status.md'):(reports/name).write_bytes(b'OLD_SUCCESS')
                history=reports/'state_history.json';history.write_bytes(b'ORIGINAL_HISTORY')
                clean={k:v for k,v in os.environ.items() if not k.startswith(('A4_','NATIVE_','PRIMARY_','DATA_CENTER_'))}
                result=subprocess.run([self.shell_binary(),'-c',prefix+script],cwd=root,
                    env={**clean,**fields},capture_output=True,text=True,timeout=15)
                self.assertEqual(result.returncode,2)
                args=(root/'invoked-args.txt').read_text().splitlines()
                self.assertEqual('--market-analysis-upstream-blocked' in args,blocked)
                self.assertEqual(args[args.index('--market-analysis-root')+1],expected_root)
                self.assertFalse((reports/'summary.json').exists())
                self.assertFalse((reports/'crisis_action_status.md').exists())
                self.assertEqual(history.read_bytes(),b'ORIGINAL_HISTORY')

    def test_current_diagnostic_sync_checks_readback_and_excludes_blocked_history(self):
        from tools.run_daily_crisis_monitor import render_report
        step=next(s for s in self.hosted_steps() if s['name']=='Sync daily crisis status to Google Drive')
        prefix='''timeout() { shift; "$@"; }
python() { "$FIXTURE_PYTHON" "$@"; }
rclone() {
  printf '%s\\n' "$*" >> invoked-sync.txt
  if [ "$1" = copy ]; then return "$COPY_EXIT"; fi
  return "$CHECK_EXIT"
}
'''
        cases=[('failure',0,0,False,0,'valid'),('success',0,0,True,0,'valid'),
               ('failure',1,0,False,1,'valid'),('failure',0,1,False,1,'valid'),
               ('failure',0,0,False,1,'truncated_json'),('failure',0,0,False,1,'mismatched_markdown'),
               ('failure',0,0,False,1,'wrong_schema'),('failure',0,0,False,1,'wrong_type')]
        for outcome,copy_exit,check_exit,history_included,exit_code,mode in cases:
            with self.subTest(outcome=outcome,copy=copy_exit,check=check_exit,mode=mode),tempfile.TemporaryDirectory() as folder:
                root=Path(folder);reports=root/'outputs/daily_crisis_monitor';reports.mkdir(parents=True)
                payload=dict(schema_version='daily-crisis-monitor-v2',current_report_status='BLOCKED',
                    data_health='DATA_BLOCKED',state=None,blockers=['CURRENT_A4_UPSTREAM_BLOCKED'],
                    research_only=True,auto_trade_allowed=False,paper_action_candidates=[])
                markdown=render_report(payload).encode('utf-8')
                if mode=='wrong_schema':payload['schema_version']='unexpected'
                summary=b'{"state":' if mode=='truncated_json' else json.dumps([] if mode=='wrong_type' else payload).encode()
                (reports/'summary.json').write_bytes(summary)
                (reports/'crisis_action_status.md').write_bytes(b'OLD_SUCCESS' if mode=='mismatched_markdown' else markdown)
                (reports/'state_history.json').write_bytes(b'ORIGINAL_HISTORY')
                result=subprocess.run([self.shell_binary(),'-c',prefix+step['run']],cwd=root,
                    env={**os.environ,'GDRIVE_READY':'yes','GDRIVE_ROOT_FOLDER_ID':'',
                         'GDRIVE_FOLDER_NAME':'fixture','DAILY_MONITOR_OUTCOME':outcome,
                         'FIXTURE_PYTHON':sys.executable,'PYTHONPATH':str(ROOT),
                         'COPY_EXIT':str(copy_exit),'CHECK_EXIT':str(check_exit)},capture_output=True,text=True,timeout=15)
                self.assertEqual(result.returncode,exit_code,result.stderr)
                self.assertEqual((reports/'state_history.json').read_bytes(),b'ORIGINAL_HISTORY')
                if mode!='valid':
                    self.assertFalse((root/'invoked-sync.txt').exists())
                    self.assertIn('incomplete current diagnostic; sync refused',result.stderr)
                    continue
                calls=(root/'invoked-sync.txt').read_text().splitlines()
                self.assertEqual(len(calls),1 if copy_exit else 2)
                for call in calls:
                    self.assertIn('--include /summary.json',call)
                    self.assertIn('--include /crisis_action_status.md',call)
                    self.assertEqual('--include /state_history.json' in call,history_included)
                if not copy_exit:self.assertIn('--one-way',calls[-1])

    def hosted_steps(self):
        workflow=yaml.safe_load((ROOT/'.github/workflows/daily_crisis_monitor.yml').read_text(encoding='utf-8'))
        return workflow['jobs']['monitor']['steps']

    def test_hosted_run_scripts_parse_as_actual_bash(self):
        with tempfile.TemporaryDirectory() as folder:
            script=Path(folder)/'step.sh'
            for step in self.hosted_steps():
                if 'run' not in step:continue
                with self.subTest(step=step['name']):
                    body=re.sub(r'\$\{\{.*?\}\}','workflow_context',step['run'],flags=re.S)
                    script.write_text(body,encoding='utf-8',newline='\n')
                    result=subprocess.run([self.shell_binary(),'-n',script.as_posix()],
                        capture_output=True,text=True,timeout=15)
                    self.assertEqual(result.returncode,0,result.stderr)

    def restore_fixture(self,mode,*,genesis='true',parent=None):
        step=next(s for s in self.hosted_steps() if s.get('id')=='a4_restore')
        # Execute the actual YAML-decoded run block. Functions intercept every
        # transport/timeout command; no real provider, credential or Drive is used.
        prefix=r'''
rclone() {
  printf '%s\n' "$*" >> "$FIXTURE_CALLS"
  case "$1" in
    lsf)
      case "$FIXTURE_MODE" in restore|copy_fail|check_fail) return 0;; esac
      return 3;;
    lsjson)
      if [ "$FIXTURE_MODE" = parent_fail ]; then return 9; fi
      printf '%s\n' "$FIXTURE_PARENT";;
    copy)
      if [ "$FIXTURE_MODE" = copy_fail ]; then return 7; fi
      printf '%s' '{"schema":"fixture-restored-v1","accepted_model":false}' > outputs/a4_research/state/namespace.json;;
    check)
      if [ "$FIXTURE_MODE" = check_fail ]; then return 8; fi;;
    *) return 99;;
  esac
}
timeout() { shift; "$@"; }
python() { "$FIXTURE_PYTHON" "$@"; }
'''
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);runner=root/'runner';runner.mkdir()
            script=root/'restore.sh';script.write_text(prefix+step['run'],encoding='utf-8',newline='\n')
            calls=root/'calls.txt'
            env=dict(os.environ,GDRIVE_READY='yes',GDRIVE_ROOT_FOLDER_ID='',GDRIVE_FOLDER_NAME='fixture',
                ALLOW_GENESIS=genesis,RUNNER_TEMP=runner.as_posix(),FIXTURE_MODE=mode,
                FIXTURE_PARENT=json.dumps([] if parent is None else parent),
                FIXTURE_PYTHON=Path(sys.executable).as_posix(),FIXTURE_CALLS=calls.as_posix())
            result=subprocess.run([self.shell_binary(),script.as_posix()],cwd=root,env=env,
                capture_output=True,text=True,timeout=20)
            marker=root/'outputs/a4_research/state/namespace.json'
            return result,(marker.read_bytes() if marker.exists() else None),calls.read_text().splitlines()

    def test_hosted_checkpoint_restores_existing_state_with_checksum(self):
        result,marker,calls=self.restore_fixture('restore')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(marker)['schema'],'fixture-restored-v1')
        self.assertTrue(any(c.startswith('copy ') and '--checksum' in c for c in calls))
        self.assertTrue(any(c.startswith('check ') and '--one-way' in c for c in calls))
        self.assertFalse(any(c.startswith('lsjson ') for c in calls))

    def test_hosted_checkpoint_genesis_requires_verified_absent_namespace(self):
        result,marker,calls=self.restore_fixture('absent',parent=[{'Name':'other_component','IsDir':True}])
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(json.loads(marker),{'schema':'a4-research-state-v1','accepted_model':False})
        self.assertTrue(any(c.startswith('lsjson ') for c in calls))
        self.assertFalse(any(c.startswith(('copy ','check ')) for c in calls))

    def test_hosted_checkpoint_refuses_genesis_after_existing_or_failed_parent(self):
        for mode,parent in (('absent',[{'Name':'a4_research','IsDir':True}]),
                            ('parent_fail',[]),('absent',{'invalid':'inventory'})):
            with self.subTest(mode=mode,parent=parent):
                result,marker,_=self.restore_fixture(mode,parent=parent)
                self.assertNotEqual(result.returncode,0)
                self.assertIsNone(marker)
        result,marker,calls=self.restore_fixture('absent',genesis='false')
        self.assertNotEqual(result.returncode,0)
        self.assertIsNone(marker)
        self.assertFalse(any(c.startswith('lsjson ') for c in calls))

    def test_hosted_checkpoint_transfer_failures_never_fall_back_to_genesis(self):
        for mode in ('copy_fail','check_fail'):
            with self.subTest(mode=mode):
                result,marker,calls=self.restore_fixture(mode)
                self.assertNotEqual(result.returncode,0)
                self.assertFalse(any(c.startswith('lsjson ') for c in calls))
                if marker:self.assertEqual(json.loads(marker)['schema'],'fixture-restored-v1')

    def test_benchmark_learning_policy_must_still_be_valid_at_execution(self):
        p,policy,resolve=fixture()
        cutoff=(learning.free.utc(p['cutoff'])+timedelta(minutes=20)).isoformat()
        policy['expires_at']=(learning.free.utc(p['cutoff'])+timedelta(minutes=10)).isoformat()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);inputs=root/'inputs';inputs.mkdir()
            with patch.object(cycle,'load_learning',return_value=(p,policy,resolve)), \
                 patch.object(learning,'fit_trial',side_effect=AssertionError('expired input fit')):
                result=cycle.run_cycle(input_root=inputs,state_root=root/'state',output_dir=root/'attempt',
                                       cutoff=cutoff,scope='A4_ONLY')
            self.assertEqual(result['learning_status'],'BLOCKED')
            self.assertFalse((root/'state').exists())
            self.assertFalse(result['a5_executed'])

    def test_a4_only_never_reads_a5_packet_or_writes_portfolio_history(self):
        from tools import a5_model_portfolio as a5
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);inputs=root/'inputs';inputs.mkdir();state=root/'state'
            # A restored A5 packet must not select a different A4 replay clock.
            (inputs/'a5_request.json').write_bytes(b'poisoned optional A5 packet')
            history=state/'model_proposals'/'old.json';history.parent.mkdir(parents=True)
            history.write_bytes(b'previous independent model proposal')
            bounded=cycle.market.bounded
            def read(path,limit):
                self.assertNotEqual(path.name,'a5_request.json')
                return bounded(path,limit)
            with patch.object(cycle.market,'bounded',side_effect=read), \
                 patch.object(a5,'decision_cutoff',side_effect=AssertionError('A5 clock called')), \
                 patch.object(a5,'load_and_build',side_effect=AssertionError('A5 allocator called')):
                result=cycle.run_cycle(input_root=inputs,state_root=state,output_dir=root/'attempt',
                                       cutoff=NOW,scope='A4_ONLY')
            self.assertEqual(result['decision_cutoff'],NOW)
            self.assertEqual(result['a5_status'],'NOT_REQUESTED')
            self.assertFalse(result['a5_executed'])
            self.assertEqual(result['a5_blockers'],[])
            self.assertEqual(result['a4_cycle_status'],'PARTIAL_RESEARCH')
            self.assertEqual(result['market_status'],'DATA_BLOCKED')
            self.assertEqual(result['quantitative_outlook_status'],'BLOCKED')
            self.assertFalse(list((root/'attempt').glob('model_portfolio.*')))
            self.assertEqual(history.read_bytes(),b'previous independent model proposal')
            self.assertEqual(list(state.rglob('*.json')),[history])

    def test_a4_and_combined_completion_have_separate_scope(self):
        p,policy,resolve=fixture()
        cutoff=(learning.free.utc(p['cutoff'])+timedelta(minutes=20)).isoformat()
        # Isolate orchestration from Source/rights admission. This synthetic
        # gate result is never actual input, learning or forecast evidence.
        ready=dict(schema='market-analysis-report-v2',status='READY_RESEARCH_ONLY',
                   cutoff=cutoff,session=p['sessions'][-1]['session'],
                   enhanced_readiness=dict(funding=True,liquidity=True,bank_credit=True,macro=True))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);inputs=root/'inputs';inputs.mkdir()
            (inputs/'request.json').write_bytes(b'synthetic orchestration only')
            (inputs/'request.sha256').write_text('a'*64)
            with patch.object(cycle.market,'verify_request'), \
                 patch.object(cycle.market,'load_report',return_value=ready), \
                 patch.object(cycle.market,'render_report',return_value='synthetic orchestration only'), \
                 patch.object(cycle,'load_learning',return_value=(p,policy,resolve)):
                for scope in cycle.SCOPES:
                    result=cycle.run_cycle(input_root=inputs,state_root=root/(scope+'-state'),
                        output_dir=root/scope,cutoff=cutoff,scope=scope)
                    self.assertEqual(result['a4_cycle_status'],'COMPLETE_RESEARCH_ONLY')
                    self.assertEqual(result['quantitative_outlook_status'],'INSUFFICIENT_EVIDENCE')
                    self.assertEqual(result['fixed_forecast_count'],0)
                    self.assertFalse(result['accepted_model_changed'])
                    self.assertFalse(result['durable_remote_verified'])
                    if scope=='A4_ONLY':
                        self.assertEqual(result['status'],'COMPLETE_RESEARCH_ONLY')
                        self.assertEqual(result['completion_scope'],'A4_CYCLE')
                    else:
                        self.assertEqual(result['status'],'PARTIAL_RESEARCH')
                        self.assertEqual(result['completion_scope'],'A4_A5_CYCLE')
                        self.assertEqual(result['a5_status'],'BLOCKED')
                        self.assertTrue((root/scope/'model_portfolio.json').is_file())
                ready['enhanced_readiness']['macro']=False
                result=cycle.run_cycle(input_root=inputs,state_root=root/'partial-state',
                    output_dir=root/'partial',cutoff=cutoff,scope='A4_ONLY')
                self.assertEqual(result['status'],'PARTIAL_RESEARCH')
                self.assertEqual(result['a4_cycle_status'],'PARTIAL_RESEARCH')

    def test_invalid_scope_refuses_before_attempt_or_state_creation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with self.assertRaisesRegex(ValueError,'A4_RESEARCH_SCOPE'):
                cycle.run_cycle(input_root=root/'inputs',state_root=root/'state',
                    output_dir=root/'attempt',cutoff=NOW,scope='a4_only')
            self.assertEqual(list(root.iterdir()),[])

    def test_primary_market_root_preserves_separate_reviewed_learning_bundle(self):
        p,policy,resolve=fixture();cutoff=(learning.free.utc(p['cutoff'])+timedelta(minutes=20)).isoformat()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);market_root=root/'primary';market_root.mkdir();learn=root/'restored';learn.mkdir()
            original=resolve(None);sha=digest(original);policy_raw=encoded(policy)
            (learn/'original.raw').write_bytes(original);(learn/'policy.json').write_bytes(policy_raw)
            (learn/'inputs.json').write_bytes(encoded(p))
            request=dict(schema='a4-learning-request-v1',policy=dict(path='policy.json',sha256=digest(policy_raw)),
                inputs=dict(path='inputs.json',sha256=digest(encoded(p))),originals={sha:dict(path='original.raw',sha256=sha)})
            (learn/'learning_request.json').write_bytes(encoded(request))
            result=cycle.run_cycle(input_root=market_root,learning_input_root=learn,state_root=root/'state',
                output_dir=root/'attempt',cutoff=cutoff,learning_policy_sha256=digest(policy_raw))
            self.assertEqual(result['learning_status'],'RESEARCH_CYCLE_COMPLETE')
            self.assertTrue(any(e['kind']=='MONTHLY_CHALLENGER_STORED' for e in result['events']))
            self.assertEqual(result['market_status'],'DATA_BLOCKED')
            self.assertFalse(result['accepted_model_changed'])
            self.assertFalse((market_root/'learning_request.json').exists())
            (learn/'original.raw').write_bytes(b'corrupt')
            bad=cycle.run_cycle(input_root=market_root,learning_input_root=learn,state_root=root/'state',
                output_dir=root/'bad',cutoff=cutoff,learning_policy_sha256=digest(policy_raw))
            self.assertEqual(bad['learning_status'],'BLOCKED')
            with self.assertRaisesRegex(ValueError,'LEARNING_STATE_OUTPUT_OVERLAP'):
                cycle.run_cycle(input_root=market_root,learning_input_root=root/'state',state_root=root/'state',
                    output_dir=root/'overlap',cutoff=cutoff)

    def test_missing_inputs_publish_only_new_blocked_attempt_not_old_success(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);inputs=root/"inputs";inputs.mkdir()
            state=root/"state";state.mkdir()
            old=root/"attempts/old";old.mkdir(parents=True)
            (old/"cycle.json").write_bytes(b'{"status":"old_success"}')
            result=cycle.run_cycle(input_root=inputs,state_root=state,output_dir=root/"attempts/new",cutoff=NOW)
            self.assertFalse(result["a5_executed"])
            self.assertEqual(result["a5_status"],"BLOCKED")
            self.assertEqual(result["status"],"PARTIAL_RESEARCH")
            self.assertEqual(result["market_status"],"DATA_BLOCKED")
            self.assertFalse(result["durable_remote_verified"])
            self.assertEqual((old/"cycle.json").read_bytes(),b'{"status":"old_success"}')
            self.assertEqual(list(state.iterdir()),[])

    def test_existing_attempt_and_overlapping_roots_refuse_before_rewrite(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);out=root/"out";out.mkdir()
            for paths in ((root/"input",root/"state",out),(root,root/"state",root/"out2")):
                with self.subTest(paths=paths),self.assertRaises(ValueError):
                    cycle.run_cycle(input_root=paths[0],state_root=paths[1],output_dir=paths[2],cutoff=NOW)

    def test_prepared_input_policy_must_match_external_raw_pin(self):
        p,policy,resolve=fixture()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            raw_policy=json.dumps(policy,indent=2).encode();raw_inputs=encoded(p)
            (root/"policy.json").write_bytes(raw_policy);(root/"inputs.json").write_bytes(raw_inputs)
            request=dict(schema="a4-learning-request-v1",policy=dict(path="policy.json",sha256=digest(raw_policy)),
                         inputs=dict(path="inputs.json",sha256=digest(raw_inputs)),originals={})
            (root/"learning_request.json").write_bytes(encoded(request))
            with self.assertRaises(ValueError):cycle.load_learning(root,"a"*64)
            actual,loaded,_=cycle.load_learning(root,digest(raw_policy))
            self.assertEqual(actual,p);self.assertEqual(loaded,policy)

    def test_restore_rechecks_trial_bytes_and_rejects_future_or_corrupt_state(self):
        p,policy,resolve=fixture();trial=learning.fit_trial(p,policy,digest(encoded(policy)),resolve)
        with tempfile.TemporaryDirectory() as d:
            learning.store_trial(trial,d)
            self.assertEqual(cycle.restored_trials(d,NOW),[trial])
            path=next((Path(d)/"trials").iterdir());path.write_bytes(b"corrupt")
            with self.assertRaises(ValueError):cycle.restored_trials(d,NOW)

    def test_checkpoint_writer_refuses_oversize_before_durable_state_mutation(self):
        value=dict(schema="a4-weekly-score-v1",week="2026-W45",cutoff=NOW,scores=[])
        raw=encoded(value)
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/"weekly"/(digest(raw)+".json")
            with patch.object(cycle,"MAX_CHECKPOINT_BYTES",len(raw)-1),self.assertRaisesRegex(ValueError,"CHECKPOINT_SIZE"):
                cycle.store_checkpoint(target,value)
            self.assertFalse(target.parent.exists())
            with patch.object(cycle,"MAX_CHECKPOINT_BYTES",len(raw)):
                cycle.store_checkpoint(target,value)
                self.assertEqual(cycle.market.bounded(target,cycle.MAX_CHECKPOINT_BYTES),raw)
            self.assertEqual(json.loads(raw),value)

    def test_existing_workflow_runs_hosted_and_fails_without_transport_readback(self):
        workflow=yaml.safe_load((ROOT/".github/workflows/daily_crisis_monitor.yml").read_text())
        job=workflow["jobs"]["monitor"]
        self.assertEqual(job["runs-on"],"ubuntu-latest")
        self.assertFalse(job["concurrency"]["cancel-in-progress"])
        steps=job["steps"]
        run=next(s for s in steps if s.get("id")=="a4_cycle")
        self.assertIn("run_a4_research_cycle.py",run["run"])
        self.assertIn('--scope "$A4_RESEARCH_SCOPE"',run['run'])
        self.assertIn('--a5-input-root outputs/market_analysis_inputs',run['run'])
        self.assertEqual(run['env']['A4_RESEARCH_SCOPE'],"${{ vars.A4_RESEARCH_SCOPE || 'A4_ONLY' }}")
        persist=next(s for s in steps if s.get("id")=="a4_persist")
        self.assertIn("--immutable",persist["run"])
        self.assertIn("rclone check",persist["run"])
        self.assertNotIn("|| true",persist["run"])
        restore=next(s for s in steps if s.get("id")=="a4_restore")
        self.assertIn("namespace exists",restore["run"])
        final=steps[-1]
        self.assertIn('test "$PERSIST" = success',final["run"])
        self.assertIn("vars.A4_RESEARCH_ENABLED",run["if"])

    def test_monthly_trial_resumes_on_another_machine_without_refit_or_promotion(self):
        p,policy,resolve=fixture()
        cutoff=(learning.free.utc(p["cutoff"])+timedelta(minutes=20)).isoformat()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);inputs=root/"inputs";inputs.mkdir()
            raw_policy=encoded(policy);original=resolve(None);sha=digest(original)
            (inputs/"policy.json").write_bytes(raw_policy);(inputs/"inputs.json").write_bytes(encoded(p))
            (inputs/"original.raw").write_bytes(original)
            request=dict(schema="a4-learning-request-v1",policy=dict(path="policy.json",sha256=digest(raw_policy)),
                inputs=dict(path="inputs.json",sha256=digest(encoded(p))),
                originals={sha:dict(path="original.raw",sha256=sha)})
            (inputs/"learning_request.json").write_bytes(encoded(request))
            first=cycle.run_cycle(input_root=inputs,state_root=root/"machine1",output_dir=root/"attempt1",
                cutoff=cutoff,learning_policy_sha256=digest(raw_policy))
            self.assertEqual(first["learning_status"],"RESEARCH_CYCLE_COMPLETE")
            self.assertTrue(any(e["kind"]=="MONTHLY_CHALLENGER_STORED" for e in first["events"]))
            # Transport is simulated by an exact local copy, never claimed Drive proof.
            shutil.copytree(root/"machine1",root/"machine2")
            second=cycle.run_cycle(input_root=inputs,state_root=root/"machine2",output_dir=root/"attempt2",
                cutoff=cutoff,learning_policy_sha256=digest(raw_policy))
            self.assertEqual(second["learning_status"],"RESEARCH_CYCLE_COMPLETE")
            self.assertFalse(any(e["kind"]=="MONTHLY_CHALLENGER_STORED" for e in second["events"]))
            self.assertFalse(second["accepted_model_changed"])
            self.assertFalse(second["durable_remote_verified"])

    def test_restored_a5_packet_and_current_market_attempt_have_independent_roots(self):
        from tools import a5_model_portfolio as a5
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            market_root=root/'attempt-inputs'
            restored=root/'restored'
            market_root.mkdir()
            restored.mkdir()
            def put(name, value):
                raw=encoded(value)
                (restored/name).write_bytes(raw)
                return dict(path=name,sha256=digest(raw))

            policy=put('model-policy.json',dict(current_a3_review_profile=dict(
                available_at='2026-11-07T09:00:00Z',expires_at='2026-11-08T00:00:00Z')))
            put('a5_request.json',dict(schema='a5-model-proposal-request-v1',policy=policy,
                                       inputs=put('model-inputs.json',dict(as_of=NOW)),registry=put('registry.json',{})))
            # A misplaced bundle must not be used when either selected root is missing or invalid.
            (restored/'request.json').write_bytes(b'restored market request')
            args=dict(input_root=market_root,a5_input_root=restored,state_root=root/'state',
                      a5_policy_sha256=policy['sha256'],cutoff=NOW,scope='A4_A5')
            with patch.object(a5,'load_and_build',wraps=a5.load_and_build) as consume, \
                 patch.object(cycle.market,'bounded',wraps=cycle.market.bounded) as reads:
                good=cycle.run_cycle(**args,output_dir=root/'first')
                self.assertEqual(consume.call_count,1)
                model_root,_,market_report=consume.call_args.args
                self.assertEqual(model_root,restored)
                self.assertEqual(market_report['status'],'DATA_BLOCKED')
                self.assertEqual(good['a5_status'],'BLOCKED')
                self.assertNotIn(restored/'request.json',[call.args[0] for call in reads.call_args_list])
                shutil.copytree(restored,market_root,dirs_exist_ok=True)
                (restored/'model-policy.json').write_bytes(b'changed')
                cycle.run_cycle(**args,output_dir=root/'changed')
                self.assertEqual(consume.call_count,1)
            with self.assertRaisesRegex(ValueError,'A5_INPUT_STATE_OUTPUT_OVERLAP'):
                cycle.run_cycle(**dict(args,a5_input_root=root/'state'),output_dir=root/'overlap')
            only=cycle.run_cycle(**dict(args,scope='A4_ONLY',a5_input_root=root/'state'),output_dir=root/'a4')
            self.assertEqual(only['a5_status'],'NOT_REQUESTED')

    def test_fixed_report_replay_does_not_backdate_new_cloud_forecasts(self):
        from tests.a4_liquidity_analysis_smoke import raw
        old,old_policy,resolve=fixture(1600)
        trial=learning.fit_trial(old,old_policy,digest(encoded(old_policy)),resolve)
        p,policy,resolve=fixture(10000)  # Actual fixture calendar ends 2026-11-06.
        policy.update(active_trial_sha256=trial['trial_sha256'],reviewed_trial_pins=[trial['trial_sha256']],
                      expires_at='2026-11-10T00:00:00Z')
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);inputs=base/'inputs';inputs.mkdir();state=base/'state'
            learning.store_trial(trial,state)
            def put(name,value):
                body=value if type(value) is bytes else encoded(value)
                (inputs/name).write_bytes(body)
                return dict(path=name,sha256=digest(body))
            original=resolve(None);sha=digest(original)
            request=dict(schema='a4-learning-request-v1',inputs=put('learning_inputs.json',p),
                policy=put('learning_policy.json',policy),originals={sha:put('original.raw',original)})
            put('learning_request.json',request)
            specs=[]
            for sid,value in (('SOFR',4.2),('IORB',4)):
                reference=put(sid+'.csv',raw(sid,[('2026-11-06',value)]))
                specs.append(dict(kind='macro_v2',source_id='fred:'+sid,**reference,status='COLLECTED',
                                  collected_at='2026-11-06T22:00:00Z'))
            market_request=dict(schema=cycle.market.REQUEST_SCHEMA_V2,market='US',session='2026-11-06',inputs=specs,
                available_at='2026-11-07T09:00:00Z',expires_at='2026-11-10T00:00:00Z')
            reference=put('request.json',market_request);(inputs/'request.sha256').write_text(reference['sha256'])
            # A pinned clock context selects fixed replay; incomplete A5 evidence
            # deliberately remains blocked and grants no portfolio admission.
            model=dict(schema='a5-model-proposal-request-v1',inputs=put('model_inputs.json',dict(as_of=NOW)),
                registry=put('registry.json',{}),policy=put('model_policy.json',dict(current_a3_review_profile=dict(
                    available_at='2026-11-07T09:00:00Z',expires_at='2026-11-10T00:00:00Z'))))
            put('a5_request.json',model)
            arguments=dict(input_root=inputs,state_root=state,learning_policy_sha256=request['policy']['sha256'],
                           a5_policy_sha256=model['policy']['sha256'],code_sha='a'*40)
            first=cycle.run_cycle(**arguments,output_dir=base/'first',cutoff=NOW)
            self.assertTrue(first['a5_executed'])
            self.assertEqual(first['a5_status'],'BLOCKED')
            self.assertEqual(first['learning_status'],'RESEARCH_CYCLE_COMPLETE',first)
            paths=list((state/'predictions').iterdir());self.assertEqual(len(paths),1)
            captured=json.loads(paths[0].read_bytes())['predictions']
            self.assertTrue(captured);self.assertTrue(all(r['created_at']==NOW for r in captured))
            self.assertTrue((base/'first/learning_context.md').is_file())
            self.assertIn('Benchmark direction research',(base/'first/learning_context.md').read_text())
            late=cycle.run_cycle(**arguments,output_dir=base/'late',cutoff='2026-11-09T21:05:00Z')
            self.assertEqual(late['decision_cutoff'],NOW)
            self.assertEqual(late['learning_status'],'BLOCKED',late)
            self.assertEqual(list((state/'predictions').iterdir()),paths)
            self.assertEqual(late['a5_status'],'BLOCKED')


if __name__=="__main__":unittest.main()
