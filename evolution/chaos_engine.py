import hmac
import ipaddress
import json
import math
import os
import random
import threading
import time
import uuid
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from dotenv import dotenv_values

from evolution.project_config import load_project_environment

load_project_environment()

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECT_ENV = dotenv_values(PROJECT_ROOT / ".env")
CONTROLLER_PORT_IN_PROCESS_ENV = "CHAOS_CONTROLLER_PORT" in os.environ
PROCESS_CONTROLLER_PORT = os.getenv("CHAOS_CONTROLLER_PORT")

from database.events_db import log_event
from healing.healer import (
    SERVICE_NAMES,
    run_compose_command,
    service_is_healthy,
)

INTERNAL_EVENT_TOKEN = os.getenv("INTERNAL_EVENT_TOKEN", "")
CONTROLLER_ENABLED = os.getenv("CHAOS_CONTROLLER_ENABLED", "0") == "1"
CONTROLLER_BIND_ADDRESS = os.getenv("CHAOS_CONTROLLER_BIND_ADDRESS", "")
CONTROLLER_ALLOWED_CIDR = os.getenv("CHAOS_CONTROLLER_ALLOWED_CIDR", "")
AUTO_CHAOS_ENABLED = os.getenv("AUTO_CHAOS_ENABLED", "0") == "1"
MANUAL_CRASH_COOLDOWN_SECONDS = 45

try:
    if CONTROLLER_PORT_IN_PROCESS_ENV:
        controller_port = PROCESS_CONTROLLER_PORT or "8765"
    else:
        controller_port = PROJECT_ENV.get("CHAOS_CONTROLLER_PORT") or "8765"
    CONTROLLER_PORT = int(controller_port)
    AUTO_CHAOS_MIN_INTERVAL = float(os.getenv("AUTO_CHAOS_MIN_INTERVAL_SECONDS", "30"))
    AUTO_CHAOS_MAX_INTERVAL = float(os.getenv("AUTO_CHAOS_MAX_INTERVAL_SECONDS", "90"))
    MANUAL_CRASH_DELAY_SECONDS = float(os.getenv("MANUAL_CRASH_DELAY_SECONDS", "3"))
except ValueError:
    CONTROLLER_PORT = 0
    AUTO_CHAOS_MIN_INTERVAL = 0
    AUTO_CHAOS_MAX_INTERVAL = 0
    MANUAL_CRASH_DELAY_SECONDS = 0
    CONTROLLER_ENABLED = False
    AUTO_CHAOS_ENABLED = False

_automatic_chaos_stop = None
_automatic_chaos_thread = None
_controller_server = None
_controller_server_thread = None
_controller_lock = threading.Lock()
_controller_shutdown_requested = threading.Event()
_controller_shutdown_intent_lock = threading.Lock()
_crash_state_lock = threading.Lock()
_controller_work_condition = threading.Condition(_crash_state_lock)
_crashes_in_progress = set()
_controller_request_threads = set()
_crash_workers = {}
_active_crash_operations = set()
_last_manual_crash_at = None


def log_line(message):
    print(f"[CHAOS] {message}", flush=True)


def _chaos_event(name, event_type, detail):
    log_event(name, event_type, detail=detail)
    log_line(f"{event_type} for {name}: {detail}")


def validate_controller_config(bind_address, allowed_cidr, token):
    if not bind_address or not allowed_cidr or not token:
        raise ValueError("bind address, allowed CIDR and token are required")

    try:
        address = ipaddress.ip_address(bind_address.strip())
    except ValueError as exc:
        raise ValueError("bind address must be a literal host interface IP") from exc

    if (
        address.version != 4
        or not address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_multicast
        or address.is_unspecified
    ):
        raise ValueError("bind address must be a private, non-loopback IPv4 address")

    try:
        network = ipaddress.ip_network(allowed_cidr.strip(), strict=True)
    except ValueError as exc:
        raise ValueError("allowed CIDR must be a strict IPv4 network") from exc

    if (
        network.version != 4
        or not network.is_private
        or network.is_loopback
        or network.prefixlen < 16
        or network.prefixlen > 32
    ):
        raise ValueError(
            "allowed CIDR must be private, non-loopback and between /16 and /32"
        )

    if len(token.encode("utf-8")) < 32 or token != token.strip():
        raise ValueError("internal token must be at least 32 bytes with no surrounding whitespace")

    return str(address), network


def _controller_peer_check_results(
    source_address,
    provided_token,
    allowed_network,
    expected_token,
):
    peer_allowed = False
    if isinstance(source_address, str):
        try:
            source_ip = ipaddress.ip_address(source_address)
        except ValueError:
            pass
        else:
            peer_allowed = (
                source_ip.version == allowed_network.version
                and source_ip in allowed_network
            )

    token_matches = (
        isinstance(provided_token, str)
        and isinstance(expected_token, str)
        and hmac.compare_digest(provided_token, expected_token)
    )
    return peer_allowed, token_matches


def validate_controller_peer(source_address, provided_token, allowed_network, expected_token):
    peer_allowed, token_matches = _controller_peer_check_results(
        source_address,
        provided_token,
        allowed_network,
        expected_token,
    )
    return peer_allowed and token_matches


def request_controller_shutdown():
    with _controller_shutdown_intent_lock:
        _controller_shutdown_requested.set()


def controller_accepting_requests():
    with _controller_shutdown_intent_lock:
        return not _controller_shutdown_requested.is_set()


@contextmanager
def controller_work_admission():
    with _controller_shutdown_intent_lock:
        yield not _controller_shutdown_requested.is_set()


def _drain_controller_work():
    next_report = time.monotonic() + 30
    while True:
        try:
            with _controller_work_condition:
                pending = (
                    len(_controller_request_threads)
                    + len(_crash_workers)
                    + len(_active_crash_operations)
                )
                if pending == 0:
                    return
                _controller_work_condition.wait(timeout=1)
        except Exception as exc:
            log_line(
                "Could not verify controller work drain "
                f"({type(exc).__name__}); continuing to wait."
            )
            time.sleep(1)
            continue

        now = time.monotonic()
        if now >= next_report:
            with _controller_work_condition:
                log_line(
                    "Controller work is still active during shutdown: "
                    f"requests={len(_controller_request_threads)}, "
                    f"workers={len(_crash_workers)}, "
                    f"operations={len(_active_crash_operations)}."
                )
            next_report = now + 30


def trigger_real_failure(name, source="manual", request_id=None):
    if name not in SERVICE_NAMES:
        return False, "Unknown service"

    current_thread = threading.current_thread()
    with _controller_shutdown_intent_lock:
        if _controller_shutdown_requested.is_set():
            return False, "Controller is shutting down"
        with _controller_work_condition:
            _active_crash_operations.add(current_thread)

    try:
        if not service_is_healthy(name):
            _chaos_event(
                name,
                "crash_failed",
                f"Target service was not healthy when the crash worker ran; "
                f"request_id={request_id or 'automatic'}",
            )
            return False, "Target service is not healthy"

        with _controller_shutdown_intent_lock:
            if _controller_shutdown_requested.is_set():
                return False, "Controller is shutting down"
        _chaos_event(
            name,
            "crash_started",
            f"{source} crash operation started; request_id={request_id or 'automatic'}",
        )
        success, _ = run_compose_command("kill", name)

        if not success:
            _chaos_event(
                name,
                "crash_failed",
                f"Docker Compose could not terminate the target service; request_id={request_id or 'automatic'}",
            )
            return False, "Docker Compose failure request failed"

        _chaos_event(
            name,
            "crash_succeeded",
            f"Docker Compose terminated the target service; request_id={request_id or 'automatic'}",
        )
        return True, "Failure triggered"
    finally:
        with _controller_work_condition:
            _active_crash_operations.discard(current_thread)
            _controller_work_condition.notify_all()


def _scheduled_failure_worker(name, source, request_id, delay_seconds, ready):
    try:
        ready.wait()
        if delay_seconds > 0:
            if _controller_shutdown_requested.wait(delay_seconds):
                return
        elif delay_seconds < 0:
            time.sleep(delay_seconds)
        trigger_real_failure(name, source=source, request_id=request_id)
    except Exception as exc:
        _chaos_event(
            name,
            "crash_failed",
            f"Crash worker raised {type(exc).__name__}; request_id={request_id}",
        )
    finally:
        with _controller_work_condition:
            _crashes_in_progress.discard(name)
            _crash_workers.pop(request_id, None)
            _controller_work_condition.notify_all()


def schedule_real_failure(name, source="manual", delay_seconds=0):
    global _last_manual_crash_at

    if name not in SERVICE_NAMES:
        return False, None, "unknown_service", 0
    with _controller_shutdown_intent_lock:
        if _controller_shutdown_requested.is_set():
            return False, None, "controller_shutting_down", 0
    if not service_is_healthy(name):
        _chaos_event(
            name,
            "crash_failed",
            "Crash request rejected because the target was not healthy",
        )
        return False, None, "not_healthy", 0

    worker = None
    with _controller_shutdown_intent_lock:
        if _controller_shutdown_requested.is_set():
            return False, None, "controller_shutting_down", 0
        with _controller_work_condition:
            if _crashes_in_progress:
                return False, None, "in_progress", 0
            if source == "manual" and _last_manual_crash_at is not None:
                elapsed = time.monotonic() - _last_manual_crash_at
                remaining = MANUAL_CRASH_COOLDOWN_SECONDS - elapsed
                if remaining > 0:
                    return False, None, "cooldown", int(math.ceil(remaining))
            _crashes_in_progress.add(name)
            request_id = uuid.uuid4().hex
            ready = threading.Event()
            worker = threading.Thread(
                target=_scheduled_failure_worker,
                args=(name, source, request_id, delay_seconds, ready),
                daemon=True,
            )
            _crash_workers[request_id] = worker
            try:
                worker.start()
            except RuntimeError:
                _crash_workers.pop(request_id, None)
                _crashes_in_progress.discard(name)
                _controller_work_condition.notify_all()
                worker = None
            else:
                if source == "manual":
                    _last_manual_crash_at = time.monotonic()

    if worker is None:
        _chaos_event(
            name,
            "crash_failed",
            f"Could not start crash worker; request_id={request_id}",
        )
        return False, None, "worker_unavailable", 0

    try:
        _chaos_event(
            name,
            "crash_accepted",
            f"{source} crash accepted; request_id={request_id}",
        )
    except Exception as exc:
        log_line(f"Could not persist crash acceptance event: {type(exc).__name__}")
    finally:
        ready.set()
    return True, request_id, None, MANUAL_CRASH_COOLDOWN_SECONDS


class _TrackedControllerHTTPServer(ThreadingHTTPServer):
    def process_request(self, request, client_address):
        request_thread = threading.Thread(
            target=self._serve_tracked_request,
            args=(request, client_address),
            daemon=True,
        )
        with _controller_work_condition:
            _controller_request_threads.add(request_thread)
        try:
            request_thread.start()
        except Exception:
            with _controller_work_condition:
                _controller_request_threads.discard(request_thread)
                _controller_work_condition.notify_all()
            self.shutdown_request(request)
            raise

    def _serve_tracked_request(self, request, client_address):
        try:
            self.process_request_thread(request, client_address)
        finally:
            with _controller_work_condition:
                _controller_request_threads.discard(threading.current_thread())
                _controller_work_condition.notify_all()


def start_local_controller():
    global _controller_server, _controller_server_thread

    if not CONTROLLER_ENABLED:
        log_line("Local chaos controller disabled (CHAOS_CONTROLLER_ENABLED is not 1)")
        return None

    try:
        bind_address, allowed_network = validate_controller_config(
            CONTROLLER_BIND_ADDRESS,
            CONTROLLER_ALLOWED_CIDR,
            INTERNAL_EVENT_TOKEN,
        )
    except ValueError as exc:
        log_line(f"Local chaos controller disabled: invalid configuration ({exc})")
        return None

    if not 1 <= CONTROLLER_PORT <= 65535:
        log_line("Local chaos controller disabled: port configuration is invalid")
        return None

    if not math.isfinite(MANUAL_CRASH_DELAY_SECONDS) or MANUAL_CRASH_DELAY_SECONDS < 2:
        log_line("Local chaos controller disabled: manual crash delay must be at least 2 seconds")
        return None

    if _controller_server is not None:
        return _controller_server

    class ControllerHandler(BaseHTTPRequestHandler):
        def _respond(self, code, payload):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.path != "/trigger":
                self._respond(404, {"status": "error"})
                return

            if not controller_accepting_requests():
                self._respond(503, {"status": "shutting_down"})
                return

            provided_token = self.headers.get("X-Internal-Event-Token", "")
            peer_ip = self.client_address[0]
            peer_allowed, token_matched = _controller_peer_check_results(
                peer_ip,
                provided_token,
                allowed_network,
                INTERNAL_EVENT_TOKEN,
            )
            if not (peer_allowed and token_matched):
                log_line(
                    "Controller request rejected: "
                    f"peer_ip={peer_ip} peer_allowed={peer_allowed} "
                    f"token_matched={token_matched}"
                )
                self._respond(403, {"status": "error"})
                return

            try:
                content_length = int(self.headers.get("Content-Length", "0"))
                if content_length < 1 or content_length > 4096:
                    raise ValueError("Invalid request size")
                payload = json.loads(self.rfile.read(content_length))
            except (ValueError, json.JSONDecodeError):
                self._respond(400, {"status": "error"})
                return

            name = payload.get("service_name") if isinstance(payload, dict) else None
            if name not in SERVICE_NAMES:
                self._respond(400, {"status": "error"})
                return

            accepted, request_id, reason, retry_after = schedule_real_failure(
                name,
                source="manual",
                delay_seconds=MANUAL_CRASH_DELAY_SECONDS,
            )
            if not accepted:
                if reason == "cooldown":
                    self._respond(
                        429,
                        {
                            "status": "cooldown",
                            "next_allowed_in_seconds": retry_after,
                            "retry_after_seconds": retry_after,
                        },
                    )
                    return
                status_code = 409 if reason in {"in_progress", "not_healthy"} else 503
                self._respond(
                    status_code,
                    {"status": "crash_rejected", "target": name, "reason": reason},
                )
                return

            self._respond(
                202,
                {
                    "status": "crash_accepted",
                    "target": name,
                    "request_id": request_id,
                    "event_type": "crash_accepted",
                },
            )

        def log_message(self, _format, *_args):
            return

    with _controller_lock:
        if _controller_server is not None:
            return _controller_server
        with _controller_work_condition:
            if _controller_shutdown_requested.is_set():
                return None
            try:
                server = _TrackedControllerHTTPServer(
                    (bind_address, CONTROLLER_PORT),
                    ControllerHandler,
                )
            except OSError as exc:
                log_line(f"Could not start local chaos controller: {type(exc).__name__}")
                return None

            server.daemon_threads = True
            thread = threading.Thread(
                target=server.serve_forever,
                daemon=True,
                name="chaos-controller-server",
            )
            try:
                thread.start()
            except RuntimeError:
                server.server_close()
                raise
            _controller_server = server
            _controller_server_thread = thread
            log_line(f"Local chaos controller listening on {bind_address}:{CONTROLLER_PORT}")
            return server


def stop_http_server(server, serving_thread):
    if server is None:
        return
    if serving_thread is threading.current_thread():
        raise RuntimeError("Cannot shut down an HTTP server from its serving thread")

    first_error = None
    try:
        server.shutdown()
    except Exception as exc:
        first_error = exc
    try:
        server.server_close()
    except Exception as exc:
        if first_error is None:
            first_error = exc
    finally:
        if serving_thread is not None:
            serving_thread.join()

    if first_error is not None:
        raise first_error


def stop_local_controller():
    global _controller_server, _controller_server_thread

    with _controller_lock:
        request_controller_shutdown()
        server = _controller_server
        serving_thread = _controller_server_thread
        if server is None:
            _drain_controller_work()
            return
        if serving_thread is threading.current_thread():
            raise RuntimeError(
                "Cannot stop the local controller from its serving thread"
            )

        server.shutdown()
        _drain_controller_work()
        server.server_close()
        serving_thread.join()
        _controller_server = None
        _controller_server_thread = None


def start_automatic_chaos():
    global _automatic_chaos_stop, _automatic_chaos_thread

    if not AUTO_CHAOS_ENABLED:
        log_line("Automatic chaos disabled (AUTO_CHAOS_ENABLED is not 1)")
        return None

    if (
        AUTO_CHAOS_MIN_INTERVAL <= 0
        or AUTO_CHAOS_MAX_INTERVAL < AUTO_CHAOS_MIN_INTERVAL
        or not math.isfinite(AUTO_CHAOS_MIN_INTERVAL)
        or not math.isfinite(AUTO_CHAOS_MAX_INTERVAL)
    ):
        log_line("Automatic chaos disabled: interval configuration is invalid")
        return None

    if _automatic_chaos_stop is not None:
        return _automatic_chaos_stop

    stop_event = threading.Event()

    def run():
        while not stop_event.is_set():
            delay = random.uniform(
                AUTO_CHAOS_MIN_INTERVAL,
                AUTO_CHAOS_MAX_INTERVAL,
            )
            if stop_event.wait(delay):
                break

            target = random.choice(sorted(SERVICE_NAMES))
            if not service_is_healthy(target):
                _chaos_event(
                    target,
                    "chaos_skipped",
                    "Automatic chaos skipped an unhealthy target",
                )
                continue

            accepted, _request_id, reason, _retry_after = schedule_real_failure(
                target,
                source="automatic",
            )
            if not accepted and reason != "not_healthy":
                _chaos_event(
                    target,
                    "chaos_skipped",
                    f"Automatic crash not scheduled: {reason}",
                )

    _automatic_chaos_stop = stop_event
    thread = threading.Thread(
        target=run,
        daemon=False,
        name="automatic-chaos",
    )
    _automatic_chaos_thread = thread
    try:
        thread.start()
    except BaseException:
        stop_event.set()
        if thread.ident is not None:
            thread.join()
        _automatic_chaos_stop = None
        _automatic_chaos_thread = None
        raise
    log_line(
        "Automatic chaos enabled with random intervals "
        f"between {AUTO_CHAOS_MIN_INTERVAL:g} and {AUTO_CHAOS_MAX_INTERVAL:g} seconds"
    )
    return stop_event


def stop_automatic_chaos():
    global _automatic_chaos_stop, _automatic_chaos_thread
    stop_event = _automatic_chaos_stop
    thread = _automatic_chaos_thread
    if stop_event is not None:
        stop_event.set()
    if thread is threading.current_thread():
        raise RuntimeError("Automatic chaos cannot stop itself")
    if thread is not None and thread.ident is not None:
        thread.join()
    if _automatic_chaos_stop is stop_event:
        _automatic_chaos_stop = None
    if _automatic_chaos_thread is thread:
        _automatic_chaos_thread = None


if __name__ == "__main__":
    log_line("Run monitor/monitor.py to start the host controller and monitor.")
