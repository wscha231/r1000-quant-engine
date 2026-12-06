"""Offline checks of credential diagnostics and non-disclosure boundaries."""
import contextlib
import ast
import io
import importlib.util
import json
import os
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
WORKFLOW = yaml.safe_load((ROOT / '.github/workflows/api_credentials_check.yml').read_text())
STEP = WORKFLOW['jobs']['probe']['steps'][0]
SOURCE = STEP['run'].split('\n', 1)[1].rsplit('PYTHON', 1)[0]
NS = {'__name__': 'probe_under_test'}
exec(compile(SOURCE, 'embedded_probe', 'exec'), NS)


class CredentialCheckTests(unittest.TestCase):
    def test_reviewed_master_only_no_write_workflow(self):
        self.assertEqual(WORKFLOW.get('on', WORKFLOW.get(True)), {
            'workflow_dispatch': None,
            'push': {'branches': ['master'], 'paths': ['.github/workflows/api_credentials_check.yml']},
        })
        self.assertEqual(WORKFLOW['permissions'], {})
        self.assertEqual(WORKFLOW['jobs']['probe']['if'], "github.ref == 'refs/heads/master'")
        self.assertEqual(len(WORKFLOW['jobs']['probe']['steps']), 1)
        self.assertNotIn('uses', STEP)
        self.assertLessEqual(WORKFLOW['jobs']['probe']['timeout-minutes'], 6)

    def test_error_classification(self):
        cases = [('Alpaca', 401, {}, 'AUTH_REJECTED'),
                 ('FMP', 402, {}, 'PLAN_RESTRICTED'),
                 ('Finnhub', 403, {}, 'FORBIDDEN_CHECK_KEY_PLAN_IP'),
                 ('FRED', 429, {}, 'RATE_LIMITED'),
                 ('FRED', 400, {'error_code': 400, 'error_message': 'Bad Request. The value for variable api_key is not registered.'}, 'AUTH_REJECTED'),
                 ('FRED', 400, {'error_code': 400, 'error_message': 'Bad Request. The value for variable api_key must be a 32 character string.'}, 'AUTH_REJECTED'),
                 ('FRED', 400, {'error_code': 400, 'error_message': 'Bad Request. The series does not exist.'}, 'PROVIDER_ERROR'),
                 ('FRED', 400, {'error_code': 400, 'error_message': None}, 'HTTP_ERROR'),
                 ('DART', 200, {'status': '010'}, 'AUTH_REJECTED'),
                 ('AlphaVantage', 200, {'Information': 'sensitive'}, 'PROVIDER_NOTICE_CHECK_QUOTA_PLAN'),
                 ('Finnhub', 200, {}, 'EMPTY_OR_UNEXPECTED_RESPONSE')]
        for provider, code, data, expected in cases:
            with self.subTest(provider=provider, code=code):
                self.assertEqual(NS['classify'](provider, code, data), expected)

    def test_missing_keys_make_no_requests(self):
        def forbidden(*args):
            self.fail('network called without credentials')
        with patch.dict(os.environ, {}, clear=True), patch.dict(NS, request=forbidden), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(NS['run'](), 1)
        report = json.loads(out.getvalue())
        self.assertEqual(len(report['results']), 10)
        self.assertTrue(all(r['result'] == 'MISSING_SECRET' for r in report['results']))

    def test_vendor_echo_and_exception_never_logged(self):
        canary = 'credential-canary-never-publish'
        def raises(*args):
            raise RuntimeError(canary)
        for reply in [lambda *a: (200, {'error': canary}),
                      lambda *a: (400, {'error_code': 400, 'error_message': 'The value for variable api_key ' + canary + ' is not registered.'}),
                      raises]:
            with tempfile.TemporaryDirectory() as tmp:
                summary = Path(tmp) / 'summary.md'
                env = {name: canary for name in STEP['env']}
                env['GITHUB_STEP_SUMMARY'] = str(summary)
                with patch.dict(os.environ, env, clear=True), patch.dict(NS, request=reply), contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(NS['run'](), 1)
                self.assertNotIn(canary, out.getvalue() + summary.read_text())

    def test_krx_wrong_date_is_not_success(self):
        self.assertEqual(NS['classify']('KRX', 200, {'OutBlock_1': [{'BAS_DD': '20260904', 'ISU_CD': '005930'}]}), 'PASS')
        self.assertNotEqual(NS['classify']('KRX', 200, {'OutBlock_1': [{'BAS_DD': '20260903', 'ISU_CD': '005930'}]}), 'PASS')

    def test_redirects_cannot_forward_credentials(self):
        handler = NS['NoRedirect']()
        self.assertIsNone(handler.redirect_request(None, None, 302, '', {}, 'https://example.invalid'))

    def test_success_fixtures_and_fixed_query_destinations(self):
        fixtures = [{'bars': [{'t': '2026-09-04', 'c': 1}]},
                    {'ticker': 'AAPL', 'name': 'Apple'}, {'data': [{'epsAvg': 1}]},
                    [{'symbol': 'AAPL'}], [{'symbol': 'AAPL'}],
                    {'observations': [{'value': '1'}]}, {'Symbol': 'IBM'},
                    {'status': '000', 'stock_code': '005930'},
                    {'StatisticTableList': {'row': [{}]}},
                    {'OutBlock_1': [{'BAS_DD': '20260904', 'ISU_CD': '005930'}]}]
        destinations = []
        def fake(url, *args):
            destinations.append(url)
            return 200, fixtures.pop(0)
        with patch.dict(os.environ, {name: 'dummy' for name in STEP['env']}, clear=True), patch.dict(NS, request=fake), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(NS['run'](), 0)
        self.assertEqual(len(destinations), 10)
        self.assertTrue(all(url.startswith('https://') for url in destinations))
        self.assertFalse(any('/orders' in url or '/account' in url for url in destinations))

    def test_successful_fallback_aliases_do_not_fail(self):
        for missing in [('ALPHAVANTAGE_API_KEY',), ('BOK_ECOS_API_KEY',),
                        ('ALPHAVANTAGE_API_KEY', 'BOK_ECOS_API_KEY')]:
            with self.subTest(missing=missing):
                env = {name: 'dummy' for name in STEP['env'] if name not in missing}
                with patch.dict(os.environ, env, clear=True), patch.dict(NS, request=lambda *a: (200, {}), classify=lambda *a: 'PASS'), contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(NS['run'](), 0)
                report = json.loads(out.getvalue())
                self.assertEqual(report['alias_warnings'], [])
                self.assertEqual(report['alias_notices'], [name + ': FALLBACK_USED' for name in missing])
                self.assertTrue(all(r['result'] == 'PASS' for r in report['results']))

    def test_conflicting_alias_is_visible_without_value(self):
        env = {name: 'dummy' for name in STEP['env']}
        env.update({'ECOS_API_KEY': 'alternate-canary', 'BOK_ECOS_API_KEY': 'primary-canary'})
        with patch.dict(os.environ, env, clear=True), patch.dict(NS, request=lambda *a: (200, {}), classify=lambda *a: 'PASS'), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(NS['run'](), 1)
        self.assertEqual(json.loads(out.getvalue())['alias_warnings'], ['BOK_ECOS_API_KEY: CONFLICT_PRIMARY_USED'])
        self.assertTrue(all(r['result'] == 'PASS' for r in json.loads(out.getvalue())['results']))
        self.assertNotIn('alternate-canary', out.getvalue())
        self.assertNotIn('primary-canary', out.getvalue())


class EngineCredentialDefaultsTests(unittest.TestCase):
    def test_local_entrypoint_cannot_restore_or_freeze_a_credential_default(self):
        from r1000_config import EngineConfig
        tree = ast.parse((ROOT / 'run_local.py').read_text())
        assignment = next(node for node in tree.body if isinstance(node, ast.Assign)
                          and any(isinstance(t, ast.Name) and t.id == 'COMMON_CFG_OVERRIDES'
                                  for t in node.targets))
        namespace = {'os': os}
        with patch.dict(os.environ, {}, clear=True):
            exec(compile(ast.Module(body=[assignment], type_ignores=[]), 'local_overrides', 'exec'), namespace)
            missing = EngineConfig(**namespace['COMMON_CFG_OVERRIDES'])
            self.assertTrue(not bool(missing.fred_api_key), 'local entrypoint restored a credential without environment input')
        with patch.dict(os.environ, {'FRED_API_KEY': 'local-fred-canary'}, clear=True):
            configured = EngineConfig(**namespace['COMMON_CFG_OVERRIDES'])
            self.assertTrue(configured.fred_api_key == 'local-fred-canary')
        self.assertFalse('canary' in repr(configured), 'credential appeared in config representation')

    def test_credential_default_failure_does_not_echo_the_value(self):
        canary = 'private-default-canary-never-echo'
        fake = type('UntrustedConfig', (), {'fred_api_key': canary, 'alpha_vantage_api_key': canary})()
        for name in ('test_missing_environment_has_no_embedded_provider_keys',
                     'test_local_entrypoint_cannot_restore_or_freeze_a_credential_default'):
            stream = io.StringIO()
            with patch('r1000_config.EngineConfig', return_value=fake):
                result = unittest.TextTestRunner(stream=stream).run(
                    unittest.TestSuite([EngineCredentialDefaultsTests(name)]))
            self.assertFalse(result.wasSuccessful())
            self.assertFalse(canary in stream.getvalue(), 'credential echoed by failure diagnostics')

    def test_missing_environment_has_no_embedded_provider_keys(self):
        from r1000_config import EngineConfig
        with patch.dict(os.environ, {}, clear=True):
            config = EngineConfig()
        self.assertTrue(not bool(config.fred_api_key), 'FRED default must be empty without an environment credential')
        self.assertTrue(not bool(config.alpha_vantage_api_key), 'Alpha Vantage default must be empty without an environment credential')

    def test_environment_is_read_when_each_config_is_constructed(self):
        from r1000_config import EngineConfig
        with patch.dict(os.environ, {'FRED_API_KEY': 'fred-test-one', 'ALPHAVANTAGE_API_KEY': 'av-test-one'}, clear=True):
            first = EngineConfig()
        with patch.dict(os.environ, {'FRED_API_KEY': 'fred-test-two', 'ALPHAVANTAGE_API_KEY': 'av-test-two'}, clear=True):
            second = EngineConfig()
        self.assertTrue(first.fred_api_key == 'fred-test-one' and second.fred_api_key == 'fred-test-two')
        self.assertTrue(first.alpha_vantage_api_key == 'av-test-one' and second.alpha_vantage_api_key == 'av-test-two')

    def test_legacy_alias_explicit_override_and_repr(self):
        from r1000_config import EngineConfig
        with patch.dict(os.environ, {'ALPHA_VANTAGE_API_KEY': 'legacy-alias-canary'}, clear=True):
            alias = EngineConfig()
            explicit = EngineConfig(fred_api_key='explicit-fred-canary', alpha_vantage_api_key='explicit-av-canary')
        self.assertTrue(alias.alpha_vantage_api_key == 'legacy-alias-canary')
        self.assertTrue(explicit.fred_api_key == 'explicit-fred-canary')
        self.assertTrue(explicit.alpha_vantage_api_key == 'explicit-av-canary')
        self.assertFalse('canary' in repr(alias) + repr(explicit), 'credential appeared in config representation')


def load_tests(loader, standard_tests, pattern):
    # Preserve the frozen validator; extend its existing Tier-1 entrypoint.
    for filename in ('twelve_data_credential_preflight_smoke.py', 'twelve_private_capture_smoke.py',
                     'alpaca_sip_private_backfill_v1_smoke.py'):
        path = ROOT / 'tests' / filename
        spec = importlib.util.spec_from_file_location(filename.removesuffix('.py') + '_registered', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        standard_tests.addTests(loader.loadTestsFromModule(module))
    return standard_tests


if __name__ == '__main__':
    unittest.main()
