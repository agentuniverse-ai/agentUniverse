"""Security regressions for pre-auth /service_run and sample code-exec tools."""

import importlib.util
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from agentuniverse.agent_serve.web import web_booster
from agentuniverse.agent_serve.web.flask_server import app
from agentuniverse.agent_serve.web.service_auth import (
    configure_service_auth,
    reset_service_auth,
)

ROOT = Path(__file__).resolve().parents[4]


class ServiceAuthTest(unittest.TestCase):
    def setUp(self):
        reset_service_auth()
        app.config["TESTING"] = True
        self.client = app.test_client()

    def tearDown(self):
        reset_service_auth()

    def test_service_run_rejects_anonymous_when_unconfigured(self):
        response = self.client.post("/service_run", json={"service_id": "svc", "params": {}})
        self.assertEqual(response.status_code, 401)
        self.assertFalse(response.get_json()["success"])

    def test_service_run_rejects_missing_and_wrong_key(self):
        configure_service_auth({"service_api_keys": "top-secret-key"})
        missing = self.client.post("/service_run", json={"service_id": "svc", "params": {}})
        wrong = self.client.post(
            "/service_run",
            json={"service_id": "svc", "params": {}},
            headers={"Authorization": "Bearer wrong"},
        )
        self.assertEqual(missing.status_code, 401)
        self.assertEqual(wrong.status_code, 401)

    def test_service_run_accepts_valid_bearer_and_x_api_key(self):
        configure_service_auth({"service_api_keys": ["top-secret-key"]})

        class FakeServiceInstance:
            def __init__(self, service_code):
                self.service_code = service_code

            def run(self, **kwargs):
                return "ok"

        with patch("agentuniverse.agent_serve.web.flask_server.ServiceInstance", FakeServiceInstance):
            bearer = self.client.post(
                "/service_run",
                json={"service_id": "svc", "params": {}},
                headers={"Authorization": "Bearer top-secret-key"},
            )
            api_key = self.client.post(
                "/service_run",
                json={"service_id": "svc", "params": {}},
                headers={"X-API-Key": "top-secret-key"},
            )
        self.assertEqual(bearer.status_code, 200)
        self.assertEqual(api_key.status_code, 200)

    def test_explicit_opt_out_allows_anonymous(self):
        configure_service_auth({"allow_unauthenticated_service_run": True})
        response = self.client.post("/service_run", json={"service_id": "svc", "params": {}})
        self.assertNotEqual(response.status_code, 401)

    def test_all_service_endpoints_are_protected(self):
        for path, method in [
            ("/service_run", "post"),
            ("/service_run_stream", "post"),
            ("/service_run_async", "post"),
            ("/service_run_result", "get"),
            ("/chat/completions", "post"),
        ]:
            with self.subTest(path=path):
                response = getattr(self.client, method)(path, json={})
                self.assertEqual(response.status_code, 401)

    def test_default_web_bind_is_loopback(self):
        captured = {}

        def fake_run(**kwargs):
            captured.update(kwargs)

        with patch("agentuniverse.agent_serve.web.flask_server.app.run", fake_run):
            web_booster.start_web_server()
        self.assertEqual(captured["host"], "127.0.0.1")


class SamplePythonRunnerGateTest(unittest.TestCase):
    def _load_runner(self, app_name):
        path = (
            ROOT / "examples" / "sample_apps" / app_name / "intelligence" / "agentic"
            / "tool" / "python_runner.py"
        )
        spec = importlib.util.spec_from_file_location(f"{app_name}_python_runner", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.PythonRunner()

    def test_sample_runners_are_disabled_by_default(self):
        for app_name in ("react_agent_app", "toolkit_demo_app", "openai_protocol_app"):
            with self.subTest(app=app_name):
                runner = self._load_runner(app_name)
                runner.client = Mock()
                self.assertFalse(runner.allow_code_execution)
                result = runner.execute("print('pwned')")
                self.assertIn("disabled", result.lower())
                runner.client.run.assert_not_called()

    def test_sample_runner_executes_only_after_opt_in(self):
        runner = self._load_runner("react_agent_app")
        runner.client = Mock()
        runner.client.run.return_value = "42"
        runner.allow_code_execution = True
        self.assertEqual(runner.execute("print(42)"), "42")
        runner.client.run.assert_called_once_with("print(42)")


if __name__ == "__main__":
    unittest.main()
