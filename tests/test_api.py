from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app import db
from app import main as app_main
from app.main import DRAINING, Handler, OpsHTTPServer


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = OpsHTTPServer(("127.0.0.1", 0), Handler, max_concurrent=16)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def setUp(self):
        DRAINING.clear()

    def request(self, path, body=None, method=None, headers=None):
        req_headers = dict(headers or {})
        request = Request(self.url + path, data=body, headers=req_headers, method=method)
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            return response.status, response.read(), dict(response.headers.items())

    def test_linux_endpoints(self):
        with patch.dict(os.environ, {"APP_VERSION": "demo", "DATABASE_URL": ""}, clear=False):
            status, body, headers = self.request("/version")
            self.assertEqual((status, json.loads(body)), (200, {"version": "demo"}))
            self.assertEqual(headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(headers.get("X-Frame-Options"), "DENY")
            self.assertEqual(headers.get("Cache-Control"), "no-store")
            self.assertTrue(headers.get("X-Request-ID"))
            self.assertEqual(self.request("/healthz")[0], 200)
            self.assertEqual(self.request("/readyz")[0], 200)
            self.assertEqual(self.request("/checks")[0], 503)

    def test_head_probes_and_request_id_propagation(self):
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            status, body, headers = self.request(
                "/healthz",
                method="HEAD",
                headers={"X-Request-ID": "trace-abc-123"},
            )
            self.assertEqual(status, 200)
            self.assertEqual(body, b"")
            self.assertEqual(headers.get("X-Request-ID"), "trace-abc-123")

    def test_database_failure_does_not_break_liveness(self):
        with patch.dict(os.environ, {"DATABASE_URL": "placeholder"}, clear=False):
            with patch("app.db.check", side_effect=RuntimeError("db down")):
                self.assertEqual(self.request("/readyz")[0], 503)
                self.assertEqual(self.request("/healthz")[0], 200)

    def test_draining_fails_readiness_but_keeps_liveness(self):
        DRAINING.set()
        try:
            status, body, _ = self.request("/readyz")
            self.assertEqual(status, 503)
            self.assertEqual(json.loads(body), {"status": "draining"})
            self.assertEqual(self.request("/healthz")[0], 200)
        finally:
            DRAINING.clear()

    def test_post_validation(self):
        with patch.dict(
            os.environ,
            {"DATABASE_URL": "placeholder", "OPS_API_TOKEN": ""},
            clear=False,
        ):
            self.assertEqual(self.request("/checks", b"[]")[0], 400)
            self.assertEqual(
                self.request("/checks", b'{"service":"api","status":"broken"}')[0],
                400,
            )
            self.assertEqual(
                self.request("/checks", b'{"service":"   ","status":"up"}')[0],
                400,
            )
            self.assertEqual(self.request("/checks", b"x" * 5000)[0], 400)
            with patch("app.db.add", return_value={"id": 1}) as add:
                self.assertEqual(
                    self.request("/checks", b'{"service":"api","status":"up"}')[0],
                    201,
                )
                add.assert_called_once_with("api", "up")

    def test_bearer_token_authentication(self):
        env = {"DATABASE_URL": "placeholder", "OPS_API_TOKEN": "supersecret123"}
        with patch.dict(os.environ, env, clear=False):
            status, _, headers = self.request("/checks", b'{"service":"api","status":"up"}')
            self.assertEqual(status, 401)
            self.assertEqual(headers.get("WWW-Authenticate"), "Bearer")

            status, _, _ = self.request(
                "/checks",
                b'{"service":"api","status":"up"}',
                headers={"Authorization": "Bearer wrongtoken"},
            )
            self.assertEqual(status, 401)

            with patch("app.db.add", return_value={"id": 2, "service": "api", "status": "up"}):
                status, _, _ = self.request(
                    "/checks",
                    b'{"service":"api","status":"up"}',
                    headers={"Authorization": "Bearer supersecret123"},
                )
                self.assertEqual(status, 201)

            with patch("app.db.recent", return_value=[]):
                self.assertEqual(self.request("/checks")[0], 200)

        with patch.dict(os.environ, {**env, "OPS_AUTH_PROTECT_READS": "true"}, clear=False):
            self.assertEqual(self.request("/checks")[0], 401)
            with patch("app.db.recent", return_value=[]):
                status, _, _ = self.request(
                    "/checks",
                    headers={"Authorization": "Bearer supersecret123"},
                )
                self.assertEqual(status, 200)

    def test_get_checks_query_params_and_errors(self):
        with patch.dict(
            os.environ,
            {"DATABASE_URL": "placeholder", "OPS_API_TOKEN": ""},
            clear=False,
        ):
            self.assertEqual(self.request("/checks?limit=0")[0], 400)
            self.assertEqual(self.request("/checks?limit=999")[0], 400)
            self.assertEqual(self.request("/checks?limit=abc")[0], 400)

            with patch(
                "app.db.recent",
                return_value=[{"id": 1, "service": "web", "status": "up"}],
            ) as recent:
                status, body, _ = self.request("/checks?limit=10&service=web")
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(body)["checks"][0]["service"], "web")
                recent.assert_called_once_with(limit=10, service="web")

            with patch("app.db.recent", side_effect=RuntimeError("boom")):
                self.assertEqual(self.request("/checks")[0], 503)

    def test_method_not_allowed_and_missing_route(self):
        self.assertEqual(self.request("/missing")[0], 404)
        self.assertEqual(self.request("/healthz", b"{}")[0], 405)

    def test_metrics_content(self):
        status, body, _ = self.request("/metrics")
        self.assertEqual(status, 200)
        self.assertIn(b"# HELP ops_http_requests_total", body)
        self.assertIn(b"ops_http_requests_total", body)
        self.assertIn(b"ops_http_request_duration_seconds_bucket", body)
        self.assertIn(b"ops_build_info", body)
        self.assertIn(b"ops_in_flight_requests", body)
        self.assertIn(b"ops_db_errors_total", body)

    def test_database_url_file_resolution(self):
        with tempfile.TemporaryDirectory() as tmp:
            secret_path = Path(tmp) / "db_url"
            secret_path.write_text("postgresql://ops:pass@db:5432/ops\n", encoding="utf-8")
            with patch.dict(
                os.environ,
                {"DATABASE_URL": "", "DATABASE_URL_FILE": str(secret_path)},
                clear=False,
            ):
                self.assertEqual(db.get_database_url(), "postgresql://ops:pass@db:5432/ops")

    def test_db_add_and_recent_formatting(self):
        now = datetime(2026, 12, 8, 12, 0, 0, tzinfo=timezone.utc)
        mock_conn = MagicMock()
        mock_conn.execute.return_value.fetchone.return_value = (42, now)
        mock_conn.execute.return_value.fetchall.return_value = [(42, "payments", "up", now)]

        cm = MagicMock()
        cm.__enter__.return_value = mock_conn
        cm.__exit__.return_value = False

        with patch("app.db.connect", return_value=cm):
            created = db.add("payments", "up")
            self.assertEqual(created["id"], 42)
            self.assertEqual(created["created_at"], now.isoformat())
            rows = db.recent(limit=5, service="payments")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["service"], "payments")
            self.assertEqual(rows[0]["created_at"], now.isoformat())

    def test_require_auth_fails_closed_without_token(self):
        env = {
            "DATABASE_URL": "placeholder",
            "OPS_API_TOKEN": "",
            "OPS_API_TOKEN_FILE": "",
            "OPS_REQUIRE_AUTH": "true",
        }
        with patch.dict(os.environ, env, clear=False):
            with patch("app.db.add") as add:
                status, _, _ = self.request("/checks", b'{"service":"api","status":"up"}')
                self.assertEqual(status, 401)
                add.assert_not_called()
            with patch("app.db.recent", return_value=[]):
                self.assertEqual(self.request("/checks")[0], 401)
            self.assertEqual(self.request("/healthz")[0], 200)

    def test_main_refuses_to_start_when_auth_required_without_token(self):
        env = {"OPS_REQUIRE_AUTH": "true", "OPS_API_TOKEN": "", "OPS_API_TOKEN_FILE": ""}
        with patch.dict(os.environ, env, clear=False):
            with self.assertRaises(SystemExit):
                app_main.main()

    def test_api_token_file_is_honored(self):
        with tempfile.TemporaryDirectory() as tmp:
            token_path = Path(tmp) / "token"
            token_path.write_text("file-token-0123456789abcdef\n", encoding="utf-8")
            env = {
                "DATABASE_URL": "placeholder",
                "OPS_API_TOKEN": "",
                "OPS_API_TOKEN_FILE": str(token_path),
            }
            with patch.dict(os.environ, env, clear=False):
                self.assertEqual(
                    self.request("/checks", b'{"service":"api","status":"up"}')[0], 401
                )
                with patch("app.db.add", return_value={"id": 3}):
                    status, _, _ = self.request(
                        "/checks",
                        b'{"service":"api","status":"up"}',
                        headers={"Authorization": "Bearer file-token-0123456789abcdef"},
                    )
                    self.assertEqual(status, 201)

    def test_wait_for_in_flight_drains_and_times_out(self):
        with app_main.LOCK:
            app_main.IN_FLIGHT += 1

        def finish():
            with app_main.LOCK:
                app_main.IN_FLIGHT -= 1

        timer = threading.Timer(0.1, finish)
        timer.start()
        self.assertEqual(app_main.wait_for_in_flight(2.0), 0)
        timer.join()

        with app_main.LOCK:
            app_main.IN_FLIGHT += 1
        try:
            self.assertEqual(app_main.wait_for_in_flight(0.1), 1)
        finally:
            finish()
