"""Ops Status HTTP API service with production-ready reliability and observability."""
from collections import Counter
from datetime import datetime, timezone
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import signal
import sys
from threading import BoundedSemaphore, Event, Lock, Thread
import time
from urllib.parse import parse_qs, urlsplit
import uuid

from app import db

BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5)
REQUESTS = Counter()
LATENCY = Counter()
DB_ERRORS = Counter()
IN_FLIGHT = 0
START_TIME = time.time()
LOCK = Lock()
DRAINING = Event()
APP_PATHS = {"/healthz", "/readyz", "/version", "/checks", "/metrics"}
REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
MAX_BODY_BYTES = 4096


def _escape_prom_label(value):
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _get_api_token():
    token = os.getenv("OPS_API_TOKEN", "").strip()
    if token:
        return token
    token_file = os.getenv("OPS_API_TOKEN_FILE", "").strip()
    if token_file:
        return Path(token_file).read_text(encoding="utf-8").strip()
    return ""


def _truthy(value):
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _auth_required():
    """Fail closed when production sets OPS_REQUIRE_AUTH but no token is configured."""
    return _truthy(os.getenv("OPS_REQUIRE_AUTH", "false"))


def _log_json(level, event, **fields):
    payload = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "level": level,
        "event": event,
        **fields,
    }
    sys.stderr.write(json.dumps(payload, separators=(",", ":")) + "\n")
    sys.stderr.flush()


def metrics():
    version = _escape_prom_label(os.getenv("APP_VERSION", "dev"))
    with LOCK:
        lines = [
            "# HELP ops_build_info Build and version metadata for the Ops Status API.",
            "# TYPE ops_build_info gauge",
            f'ops_build_info{{version="{version}"}} 1',
            "# HELP ops_process_start_time_seconds Process start time in unix epoch seconds.",
            "# TYPE ops_process_start_time_seconds gauge",
            f"ops_process_start_time_seconds {START_TIME:.3f}",
            "# HELP ops_in_flight_requests Number of HTTP requests currently being served.",
            "# TYPE ops_in_flight_requests gauge",
            f"ops_in_flight_requests {IN_FLIGHT}",
            "# HELP ops_http_requests_total Total HTTP requests handled by status code.",
            "# TYPE ops_http_requests_total counter",
            *[
                f'ops_http_requests_total{{code="{code}"}} {count}'
                for code, count in sorted(REQUESTS.items())
            ],
            "# HELP ops_db_errors_total Total database errors encountered by operation.",
            "# TYPE ops_db_errors_total counter",
            *[
                f'ops_db_errors_total{{operation="{_escape_prom_label(op)}"}} {count}'
                for op, count in sorted(DB_ERRORS.items())
            ],
            "# HELP ops_http_request_duration_seconds HTTP request latency distribution.",
            "# TYPE ops_http_request_duration_seconds histogram",
            *[
                f'ops_http_request_duration_seconds_bucket{{le="{b}"}} {LATENCY[b]}'
                for b in BUCKETS
            ],
            f'ops_http_request_duration_seconds_bucket{{le="+Inf"}} {LATENCY["count"]}',
            f'ops_http_request_duration_seconds_count {LATENCY["count"]}',
            f'ops_http_request_duration_seconds_sum {LATENCY["sum"]}',
        ]
    return ("\n".join(lines) + "\n").encode("utf-8")


class OpsHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 128

    def __init__(self, server_address, handler_class, max_concurrent=64):
        super().__init__(server_address, handler_class)
        self.concurrency_limit = BoundedSemaphore(max(1, int(max_concurrent)))


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def setup(self):
        super().setup()
        timeout = max(1, int(os.getenv("OPS_SOCKET_TIMEOUT", "10")))
        self.connection.settimeout(timeout)

    def log_message(self, format, *args):
        _log_json("info", "http_server", message=format % args)

    def log_request(self, code="-", size="-"):
        return

    def log_error(self, format, *args):
        _log_json("error", "http_error", message=format % args)

    def _resolve_request_id(self):
        inbound = self.headers.get("X-Request-ID", "").strip()
        if inbound and REQUEST_ID_RE.match(inbound):
            return inbound
        return uuid.uuid4().hex

    def _is_authorized(self, method):
        token = _get_api_token()
        if not token:
            # Lab mode allows open access; production mode (OPS_REQUIRE_AUTH) fails closed.
            return not _auth_required()
        if method == "GET" and not _truthy(os.getenv("OPS_AUTH_PROTECT_READS", "false")):
            return True
        auth_header = self.headers.get("Authorization", "")
        prefix = "Bearer "
        if not auth_header.startswith(prefix):
            return False
        supplied = auth_header[len(prefix):].strip()
        return hmac.compare_digest(supplied, token)

    def respond(self, status, body, kind="application/json", extra_headers=None, head_only=False):
        if isinstance(body, dict):
            body = json.dumps(body).encode("utf-8")
        elapsed = time.monotonic() - self.started
        if self.path_only != "/metrics":
            with LOCK:
                REQUESTS[status] += 1
                LATENCY["count"] += 1
                LATENCY["sum"] += elapsed
                for bucket in BUCKETS:
                    if elapsed <= bucket:
                        LATENCY[bucket] += 1
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.send_header("X-Request-ID", self.request_id)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        if not head_only:
            self.wfile.write(body)
        self.close_connection = True
        _log_json(
            "info" if status < 500 else "error",
            "http_request",
            request_id=self.request_id,
            method=self.command,
            path=self.path_only,
            status=status,
            duration_ms=round(elapsed * 1000, 2),
            remote_addr=self.client_address[0],
        )

    def do_GET(self):
        self.handle_request("GET")

    def do_HEAD(self):
        self.handle_request("HEAD")

    def do_POST(self):
        self.handle_request("POST")

    def handle_request(self, method):
        global IN_FLIGHT
        self.started = time.monotonic()
        self.request_id = self._resolve_request_id()
        parsed = urlsplit(self.path)
        self.path_only = parsed.path
        path = self.path_only
        head_only = method == "HEAD"

        semaphore = getattr(self.server, "concurrency_limit", None)
        acquired = False
        if semaphore is not None:
            acquired = semaphore.acquire(blocking=False)
            if not acquired:
                return self.respond(503, {"error": "server overloaded"}, head_only=head_only)

        with LOCK:
            IN_FLIGHT += 1
        try:
            return self._dispatch(method, path, parsed.query, head_only)
        except Exception as error:
            _log_json(
                "error",
                "unhandled_exception",
                request_id=self.request_id,
                path=path,
                error_type=type(error).__name__,
            )
            return self.respond(500, {"error": "internal server error"}, head_only=head_only)
        finally:
            with LOCK:
                IN_FLIGHT -= 1
            if acquired:
                semaphore.release()

    def _dispatch(self, method, path, query_string, head_only):
        if method == "GET" and path == "/metrics":
            return self.respond(200, metrics(), "text/plain; version=0.0.4; charset=utf-8")
        if method in ("GET", "HEAD") and path == "/healthz":
            return self.respond(200, {"status": "alive"}, head_only=head_only)
        if method in ("GET", "HEAD") and path == "/version":
            return self.respond(
                200,
                {"version": os.getenv("APP_VERSION", "dev")},
                head_only=head_only,
            )
        if method in ("GET", "HEAD") and path == "/readyz":
            if DRAINING.is_set():
                return self.respond(503, {"status": "draining"}, head_only=head_only)
            try:
                if db.get_database_url():
                    db.check()
                return self.respond(200, {"status": "ready"}, head_only=head_only)
            except Exception as error:
                with LOCK:
                    DB_ERRORS["readyz"] += 1
                self.log_error("database readiness failed: %s", type(error).__name__)
                return self.respond(503, {"status": "not ready"}, head_only=head_only)
        if path == "/checks" and method in ("GET", "POST"):
            if not self._is_authorized(method):
                return self.respond(
                    401,
                    {"error": "unauthorized"},
                    extra_headers={"WWW-Authenticate": "Bearer"},
                )
            if not db.get_database_url():
                return self.respond(503, {"error": "database is not configured"})
            if method == "POST":
                record = self.read_record()
                if record is None:
                    return self.respond(400, {"error": "provide service and status (up or down)"})
            else:
                params = parse_qs(query_string, keep_blank_values=False)
                limit = 50
                if "limit" in params:
                    try:
                        limit = int(params["limit"][0])
                        if limit < 1 or limit > 200:
                            raise ValueError("limit out of bounds")
                    except ValueError:
                        return self.respond(
                            400,
                            {"error": "limit must be an integer between 1 and 200"},
                        )
                service_filter = params.get("service", [None])[0]
                if service_filter is not None:
                    service_filter = service_filter.strip()
                    if not (1 <= len(service_filter) <= 80):
                        return self.respond(400, {"error": "invalid service filter"})
            try:
                if method == "POST":
                    result = db.add(*record)
                else:
                    if service_filter is not None or limit != 50:
                        result = {"checks": db.recent(limit=limit, service=service_filter)}
                    else:
                        result = {"checks": db.recent()}
            except Exception as error:
                with LOCK:
                    DB_ERRORS[method.lower() + "_checks"] += 1
                self.log_error("database request failed: %s", type(error).__name__)
                return self.respond(503, {"error": "database unavailable"})
            return self.respond(201 if method == "POST" else 200, result)
        return self.respond(
            405 if path in APP_PATHS else 404,
            {"error": "unsupported request"},
            head_only=head_only,
        )

    def read_record(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
            if size < 1 or size > MAX_BODY_BYTES:
                return None
            record = json.loads(self.rfile.read(size).decode("utf-8"))
            if not isinstance(record, dict):
                return None
            service = record.get("service")
            status = record.get("status")
        except (ValueError, AttributeError, OSError):
            return None
        if (
            isinstance(service, str)
            and 1 <= len(service.strip()) <= 80
            and status in ("up", "down")
        ):
            return service.strip(), status
        return None


def wait_for_in_flight(timeout_seconds, poll_seconds=0.05):
    """Block until in-flight requests finish or the timeout passes; return the remainder."""
    deadline = time.monotonic() + timeout_seconds
    while True:
        with LOCK:
            remaining = IN_FLIGHT
        if remaining == 0 or time.monotonic() >= deadline:
            return remaining
        time.sleep(poll_seconds)


def main():
    required = os.getenv("OPS_REQUIRED_CONFIG")
    if required:
        Path(required).read_text(encoding="utf-8")
    bind = os.getenv("OPS_BIND", "127.0.0.1")
    port = int(os.getenv("OPS_PORT", "8080"))
    if not (1 <= port <= 65535):
        raise ValueError(f"OPS_PORT must be between 1 and 65535, got {port}")
    max_concurrent = int(os.getenv("OPS_MAX_CONCURRENT_REQUESTS", "64"))
    drain_delay = max(0.0, float(os.getenv("OPS_SHUTDOWN_DRAIN_SECONDS", "0")))
    shutdown_timeout = max(1.0, float(os.getenv("OPS_SHUTDOWN_TIMEOUT_SECONDS", "10")))
    if _auth_required() and not _get_api_token():
        raise SystemExit(
            "OPS_REQUIRE_AUTH is enabled but neither OPS_API_TOKEN nor OPS_API_TOKEN_FILE "
            "provides a token; refusing to start with unauthenticated writes."
        )

    DRAINING.clear()
    with OpsHTTPServer((bind, port), Handler, max_concurrent=max_concurrent) as server:
        def _handle_signal(signum, _frame):
            if DRAINING.is_set():
                return
            DRAINING.set()
            _log_json("info", "shutdown_initiated", signal=signum, drain_seconds=drain_delay)

            def _shutdown():
                if drain_delay > 0:
                    time.sleep(drain_delay)
                server.shutdown()

            Thread(target=_shutdown, daemon=True).start()

        signal.signal(signal.SIGTERM, _handle_signal)
        signal.signal(signal.SIGINT, _handle_signal)

        _log_json(
            "info",
            "server_started",
            bind=bind,
            port=port,
            version=os.getenv("APP_VERSION", "dev"),
            auth_enabled=bool(_get_api_token()),
            db_configured=bool(db.get_database_url()),
        )
        try:
            server.serve_forever()
        finally:
            remaining = wait_for_in_flight(shutdown_timeout)
            db.close_pool()
            _log_json("info", "server_stopped", abandoned_requests=remaining)


if __name__ == "__main__":
    main()
