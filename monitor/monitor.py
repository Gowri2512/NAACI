
import hmac
import ipaddress
import json
import os
import sys
import threading
import time
import requests
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.append(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
)

from evolution.project_config import load_project_environment

load_project_environment()

from database.events_db import (
    log_event as persist_event,
    log_health_check,
    shutdown_healing_event_writer,
    shutdown_health_check_writer,
)
from healing.healer import health_response_is_healthy, heal_service
from evolution.bandit import select_strategy, update_score
from evolution.chaos_engine import (
    CONTROLLER_PORT,
    INTERNAL_EVENT_TOKEN,
    controller_accepting_requests,
    controller_work_admission,
    request_controller_shutdown,
    start_automatic_chaos,
    start_local_controller,
    stop_automatic_chaos,
    stop_http_server,
    stop_local_controller,
)


DATA_URL = os.getenv(
    "DATA_SERVICE_URL",
    "http://localhost:8003"
)

CHECK_INTERVAL = 3
HEALTH_LOG_INTERVAL = 30
HEAL_COOLDOWN = 15
DEFAULT_MONITOR_SHUTDOWN_PORT = 8766

LOG_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..",
    "logs",
    "events.log"
)

SERVICES = {
    "auth_service",
    "user_service",
    "data_service",
    "api_gateway",
}

SERVICE_HEALTH_URLS = {
    "api_gateway": "http://localhost:8000/health",
    "auth_service": "http://localhost:8001/health",
    "user_service": "http://localhost:8002/health",
    "data_service": "http://localhost:8003/health",
}

service_status = {
    name: "unknown" for name in SERVICES
}

last_healed = {
    name: 0 for name in SERVICES
}

last_health_logged = {
    name: 0 for name in SERVICES
}

active_failures = set()
outage_started_at = {}
outage_detected_at = {}
recovery_in_progress = set()
recovery_workers = set()
last_recovered_at = {name: 0.0 for name in SERVICES}
recovery_state_lock = threading.RLock()
monitor_stop_event = threading.Event()
RECOVERY_SHUTDOWN_TIMEOUT_SECONDS = 180
HEALING_EVENT_WRITER_SHUTDOWN_TIMEOUT_SECONDS = 10
HEALTH_WRITER_SHUTDOWN_TIMEOUT_SECONDS = 10

_shutdown_server = None
_shutdown_server_thread = None
_shutdown_server_lock = threading.Lock()


class _TrackedShutdownHTTPServer(ThreadingHTTPServer):
    def __init__(self, server_address, request_handler):
        self._request_threads_condition = threading.Condition()
        self._request_threads = set()
        super().__init__(server_address, request_handler)

    def process_request(self, request, client_address):
        request_thread = threading.Thread(
            target=self._serve_tracked_request,
            args=(request, client_address),
            daemon=True,
        )
        with self._request_threads_condition:
            self._request_threads.add(request_thread)
        try:
            request_thread.start()
        except BaseException:
            with self._request_threads_condition:
                self._request_threads.discard(request_thread)
                self._request_threads_condition.notify_all()
            self.shutdown_request(request)
            raise

    def _serve_tracked_request(self, request, client_address):
        try:
            self.process_request_thread(request, client_address)
        finally:
            with self._request_threads_condition:
                self._request_threads.discard(threading.current_thread())
                self._request_threads_condition.notify_all()

    def is_request_thread(self, thread):
        with self._request_threads_condition:
            return thread in self._request_threads

    def drain_request_threads(self):
        current_thread = threading.current_thread()
        with self._request_threads_condition:
            if current_thread in self._request_threads:
                raise RuntimeError(
                    "Cannot drain the shutdown listener from its request thread"
                )
            while self._request_threads:
                self._request_threads_condition.wait()


def _shutdown_request_is_authorized(source_address, provided_token, expected_token):
    try:
        source_ip = ipaddress.ip_address(source_address)
    except ValueError:
        return False

    return (
        source_ip.is_loopback
        and isinstance(provided_token, str)
        and isinstance(expected_token, str)
        and hmac.compare_digest(provided_token, expected_token)
    )


def start_local_shutdown_listener(port=None, token=None):
    global _shutdown_server, _shutdown_server_thread

    expected_token = INTERNAL_EVENT_TOKEN if token is None else token
    if (
        not isinstance(expected_token, str)
        or len(expected_token.encode("utf-8")) < 32
        or expected_token != expected_token.strip()
    ):
        raise ValueError("INTERNAL_EVENT_TOKEN is not valid for local shutdown")

    port_from_environment = port is None
    raw_port = (
        os.getenv("MONITOR_SHUTDOWN_PORT", str(DEFAULT_MONITOR_SHUTDOWN_PORT))
        if port_from_environment
        else port
    )
    try:
        shutdown_port = int(raw_port)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("MONITOR_SHUTDOWN_PORT must be an integer") from None

    minimum_port = 1 if port_from_environment else 0
    if not minimum_port <= shutdown_port <= 65535:
        raise ValueError("MONITOR_SHUTDOWN_PORT is outside the valid range")
    if shutdown_port != 0 and shutdown_port == CONTROLLER_PORT:
        raise ValueError("Monitor shutdown and controller ports must differ")

    class ShutdownHandler(BaseHTTPRequestHandler):
        def _respond(self, status_code, payload):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            self.wfile.flush()

        def do_GET(self):
            if not controller_accepting_requests():
                self._respond(503, {"status": "shutting_down"})
                return
            self._respond(405, {"status": "method_not_allowed"})

        def do_POST(self):
            if self.path != "/shutdown":
                self._respond(404, {"status": "not_found"})
                return

            expected_host = f"127.0.0.1:{self.server.server_address[1]}"
            if (
                self.headers.get("Host") != expected_host
                or not _shutdown_request_is_authorized(
                    self.client_address[0],
                    self.headers.get("X-Internal-Event-Token", ""),
                    expected_token,
                )
            ):
                self._respond(403, {"status": "forbidden"})
                return

            if self.headers.get("Transfer-Encoding") is not None:
                self._respond(400, {"status": "invalid_request"})
                return
            try:
                content_length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self._respond(400, {"status": "invalid_request"})
                return
            if content_length != 0:
                self._respond(400, {"status": "invalid_request"})
                return

            if not controller_accepting_requests():
                self._respond(202, {"status": "shutdown_requested"})
                return

            request_controller_shutdown()
            request_monitor_stop()
            self._respond(202, {"status": "shutdown_requested"})

        def log_message(self, _format, *_args):
            return

    with _shutdown_server_lock:
        if _shutdown_server is not None:
            return _shutdown_server

        server = _TrackedShutdownHTTPServer(
            ("127.0.0.1", shutdown_port),
            ShutdownHandler,
        )
        server.daemon_threads = True
        thread = threading.Thread(
            target=server.serve_forever,
            daemon=True,
            name="monitor-shutdown-server",
        )
        try:
            thread.start()
        except RuntimeError:
            server.server_close()
            raise

        _shutdown_server = server
        _shutdown_server_thread = thread
        return server


def stop_local_shutdown_listener():
    global _shutdown_server, _shutdown_server_thread

    with _shutdown_server_lock:
        server = _shutdown_server
        serving_thread = _shutdown_server_thread
        if server is None:
            return
        if serving_thread is threading.current_thread():
            raise RuntimeError(
                "Cannot stop the local shutdown listener from its serving thread"
            )
        if server.is_request_thread(threading.current_thread()):
            raise RuntimeError(
                "Cannot stop the local shutdown listener from its request thread"
            )

        stop_http_server(server, serving_thread)
        server.drain_request_threads()
        _shutdown_server = None
        _shutdown_server_thread = None


def log_event(
    message,
    service_name="monitor",
    event_type="monitor_info",
    strategy=None,
    recovery_time_seconds=None,
    healing_duration_seconds=None,
):
    timestamp = datetime.now(timezone.utc).isoformat()
    formatted = f"[MONITOR] [{timestamp}] {message}"

    print(formatted, flush=True)

    try:
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as file:
            file.write(formatted + "\n")
    except OSError as exc:
        print(f"[MONITOR] Could not write local event log: {exc}", flush=True)

    persist_event(
        service_name,
        event_type,
        strategy=strategy,
        recovery_time_seconds=recovery_time_seconds,
        healing_duration_seconds=healing_duration_seconds,
        detail=message,
    )



def get_simulated_failures():
    """Retrieve active simulated failures from Data Service."""

    token = os.getenv("INTERNAL_EVENT_TOKEN", "")

    if not token:
        raise RuntimeError("INTERNAL_EVENT_TOKEN is missing")

    response = requests.get(
        f"{DATA_URL}/data/resilience/simulated-failures",
        headers={
            "X-Internal-Event-Token": token
        },
        timeout=5,
    )

    response.raise_for_status()

    data = response.json()

    return data.get("services", {})


def check_service_health(name):
    url = SERVICE_HEALTH_URLS[name]
    start_time = time.perf_counter()

    try:
        response = requests.get(url, timeout=3)
        latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
        status = "healthy" if health_response_is_healthy(response, name) else "unhealthy"
        return status, latency_ms
    except requests.RequestException:
        return "unhealthy", None


def _recovery_worker(name, strategy, outage_start):
    try:
        _run_recovery(name, strategy, outage_start)
    except Exception as exc:
        try:
            log_event(
                f"Recovery worker for {name} failed unexpectedly: {type(exc).__name__}.",
                service_name=name,
                event_type="monitor_info",
            )
        except Exception as log_exc:
            print(
                f"[MONITOR] Could not report recovery worker failure for {name}: "
                f"{type(log_exc).__name__}",
                flush=True,
            )
    finally:
        with recovery_state_lock:
            recovery_in_progress.discard(name)
            recovery_workers.discard(threading.current_thread())
            last_healed[name] = time.monotonic()


def _run_recovery(name, strategy, outage_start):
    operation_succeeded = False
    healing_started_at = time.perf_counter()
    try:
        operation_succeeded, _ = heal_service(
            name,
            strategy=strategy,
            outage_started_at=outage_start,
        )
    except Exception as exc:
        log_event(
            f"Recovery worker for {name} raised {type(exc).__name__}.",
            service_name=name,
            event_type="monitor_info",
        )
    finally:
        healing_duration = round(
            time.perf_counter() - healing_started_at, 2
        )

    try:
        final_status, latency_ms = check_service_health(name)
        observed_at = datetime.now(timezone.utc)
    except Exception as exc:
        final_status, latency_ms = "unhealthy", None
        observed_at = datetime.now(timezone.utc)
        log_event(
            f"Final recovery health check for {name} raised {type(exc).__name__}.",
            service_name=name,
            event_type="monitor_info",
        )

    recovery_time = round(time.perf_counter() - outage_start, 2)
    recovered = operation_succeeded and final_status == "healthy"

    try:
        update_score(
            strategy,
            recovery_time,
            recovered,
            service_name=name,
        )
    except Exception as exc:
        log_event(
            f"Bandit update for {name} failed: {type(exc).__name__}.",
            service_name=name,
            event_type="monitor_info",
        )

    detected_at = outage_detected_at.get(name, "unknown")
    if recovered:
        log_event(
            f"Recovery attempt succeeded for {name} after {recovery_time}s.",
            service_name=name,
            event_type="heal_success",
            strategy=strategy,
            recovery_time_seconds=recovery_time,
            healing_duration_seconds=healing_duration,
        )
    else:
        log_event(
            f"Recovery attempt failed for {name} after {recovery_time}s; "
            f"health status is {final_status}.",
            service_name=name,
            event_type="heal_failed",
            strategy=strategy,
            recovery_time_seconds=recovery_time,
            healing_duration_seconds=healing_duration,
        )

    if final_status == "healthy":
        with recovery_state_lock:
            if outage_started_at.get(name) == outage_start:
                active_failures.discard(name)
                outage_started_at.pop(name, None)
                outage_detected_at.pop(name, None)
                last_recovered_at[name] = time.perf_counter()
        log_event(
            f"Service {name} health endpoint confirmed recovery; outage began at {detected_at}.",
            service_name=name,
            event_type="recovery_detected",
            strategy=strategy,
            recovery_time_seconds=recovery_time,
        )
        _persist_health_sample(name, "healthy", latency_ms, observed_at)


def _schedule_recovery(name):
    if not controller_accepting_requests():
        return False
    with recovery_state_lock:
        if monitor_stop_event.is_set():
            return False
        if name not in active_failures or name in recovery_in_progress:
            return False
        if time.monotonic() - last_healed[name] < HEAL_COOLDOWN:
            return False

        outage_start = outage_started_at[name]
        recovery_in_progress.add(name)

    try:
        strategy = select_strategy()
    except Exception as exc:
        with recovery_state_lock:
            recovery_in_progress.discard(name)
            last_healed[name] = time.monotonic()
        log_event(
            f"Could not select recovery strategy for {name}: {type(exc).__name__}.",
            service_name=name,
            event_type="monitor_info",
        )
        return False

    log_event(
        f"Bandit selected {strategy} for {name}",
        service_name=name,
        event_type="strategy_selected",
        strategy=strategy,
    )

    worker = threading.Thread(
        target=_recovery_worker,
        args=(name, strategy, outage_start),
        daemon=True,
    )
    start_error = None
    with controller_work_admission() as accepting_work:
        with recovery_state_lock:
            if not accepting_work or monitor_stop_event.is_set():
                recovery_in_progress.discard(name)
                last_healed[name] = time.monotonic()
                return False
            recovery_workers.add(worker)
            try:
                worker.start()
            except RuntimeError as exc:
                recovery_in_progress.discard(name)
                recovery_workers.discard(worker)
                last_healed[name] = time.monotonic()
                start_error = exc
    if start_error is not None:
        log_event(
            f"Could not start recovery worker for {name}: "
            f"{type(start_error).__name__}.",
            service_name=name,
            event_type="monitor_info",
        )
        return False
    return True


def _persist_health_sample(name, status, latency_ms, observed_at):
    try:
        if not log_health_check(
            name,
            status,
            latency_ms,
            observed_at=observed_at,
        ):
            print(
                f"[MONITOR] Health-check persistence failed for {name} "
                "(writer_rejected).",
                flush=True,
            )
    except Exception as exc:
        print(
            f"[MONITOR] Health-check persistence failed for {name} "
            f"({type(exc).__name__}).",
            flush=True,
        )


def _process_service_health(name):
    check_started_at = time.perf_counter()
    status, latency_ms = check_service_health(name)
    observed_at = datetime.now(timezone.utc)
    now = time.time()

    routine_health_log_due = (
        now - last_health_logged[name] >= HEALTH_LOG_INTERVAL
    )
    if routine_health_log_due:
        last_health_logged[name] = now

    detected_new_outage = False
    recovered_without_worker = False
    stale_check = False
    with recovery_state_lock:
        if check_started_at < last_recovered_at[name]:
            stale_check = True
        else:
            service_status[name] = status

            if status == "unhealthy":
                if name not in active_failures:
                    active_failures.add(name)
                    outage_started_at[name] = time.perf_counter()
                    outage_detected_at[name] = datetime.now(timezone.utc).isoformat()
                    detected_new_outage = True
            elif name in active_failures and name not in recovery_in_progress:
                active_failures.discard(name)
                outage_started_at.pop(name, None)
                outage_detected_at.pop(name, None)
                recovered_without_worker = True

    if detected_new_outage:
        log_event(
            f"Actual HTTP health check detected an outage for {name} at "
            f"{outage_detected_at.get(name, 'unknown')}.",
            service_name=name,
            event_type="failure_detected",
        )

    if recovered_without_worker:
        log_event(
            f"Health endpoint confirmed {name} recovered without a recovery worker.",
            service_name=name,
            event_type="recovery_detected",
        )

    if routine_health_log_due or detected_new_outage or recovered_without_worker:
        _persist_health_sample(name, status, latency_ms, observed_at)

    if not stale_check and status == "unhealthy":
        _schedule_recovery(name)


def _wait_for_recovery_workers(timeout):
    deadline = time.monotonic() + timeout
    while True:
        with recovery_state_lock:
            workers = tuple(recovery_workers)
        if not workers:
            return True, 0

        for worker in workers:
            remaining = max(0.0, deadline - time.monotonic())
            if remaining <= 0:
                break
            worker.join(remaining)

        with recovery_state_lock:
            remaining_workers = sum(worker.is_alive() for worker in recovery_workers)
        if remaining_workers == 0:
            return True, 0
        if time.monotonic() >= deadline:
            return False, remaining_workers


def request_monitor_stop():
    with recovery_state_lock:
        already_requested = monitor_stop_event.is_set()
        monitor_stop_event.set()
    return not already_requested


def _drain_recovery_workers():
    while True:
        workers_stopped, remaining_workers = _wait_for_recovery_workers(
            RECOVERY_SHUTDOWN_TIMEOUT_SECONDS
        )
        if workers_stopped:
            return True
        print(
            "[MONITOR] Recovery workers are still active; continuing graceful "
            f"shutdown wait: {remaining_workers}.",
            flush=True,
        )


def _run_cleanup_action(label, action):
    interrupted = False
    while True:
        try:
            return True, action(), interrupted
        except KeyboardInterrupt:
            interrupted = True
        except Exception as exc:
            print(
                f"[MONITOR] Could not complete {label}: "
                f"{type(exc).__name__}; retrying.",
                flush=True,
            )
            try:
                time.sleep(1)
            except KeyboardInterrupt:
                interrupted = True


def monitor_loop(stop_event=None):
    stop_event = stop_event or monitor_stop_event

    try:
        log_event(
            "Independent HTTP health monitor started.",
            event_type="monitor_started",
        )
        log_event(f"Watching {len(SERVICES)} services.")

        while not stop_event.is_set():
            try:
                for name in sorted(SERVICES):
                    if stop_event.is_set():
                        break
                    try:
                        _process_service_health(name)
                    except Exception as exc:
                        message = (
                            f"Health-check processing for {name} failed "
                            f"with {type(exc).__name__}."
                        )
                        try:
                            log_event(
                                message,
                                service_name=name,
                                event_type="monitor_info",
                            )
                        except Exception as log_exc:
                            print(
                                f"[MONITOR] {message} Could not log failure: "
                                f"{type(log_exc).__name__}.",
                                flush=True,
                            )

            except Exception as exc:
                log_event(f"Monitor error: {type(exc).__name__}.")

            if stop_event.wait(CHECK_INTERVAL):
                break
    finally:
        active_exception = sys.exc_info()[1]
        cleanup_errors = []
        interrupted_during_cleanup = False

        for label, cleanup in (
            ("monitor stop request", request_monitor_stop),
            ("controller shutdown request", request_controller_shutdown),
            ("automatic chaos stop", stop_automatic_chaos),
            ("controller listener", stop_local_controller),
            ("shutdown listener", stop_local_shutdown_listener),
        ):
            completed, error, interrupted = _run_cleanup_action(label, cleanup)
            interrupted_during_cleanup = (
                interrupted_during_cleanup or interrupted
            )
            if not completed:
                exc = error
                cleanup_errors.append(f"{label}: {type(exc).__name__}")
                print(
                    f"[MONITOR] Could not stop {label}: {type(exc).__name__}.",
                    flush=True,
                )

        drain_completed, drain_result, interrupted = _run_cleanup_action(
            "recovery worker drain",
            _drain_recovery_workers,
        )
        interrupted_during_cleanup = interrupted_during_cleanup or interrupted
        if not drain_completed or drain_result is not True:
            cleanup_errors.append("recovery workers could not be confirmed drained")
            print(
                "[MONITOR] Recovery workers could not be confirmed drained; "
                "leaving persistence writers open.",
                flush=True,
            )
        else:
            event_writer_stopped, event_result, interrupted = _run_cleanup_action(
                "healing-event writer shutdown",
                lambda: shutdown_healing_event_writer(
                    HEALING_EVENT_WRITER_SHUTDOWN_TIMEOUT_SECONDS
                ),
            )
            interrupted_during_cleanup = (
                interrupted_during_cleanup or interrupted
            )
            if not event_writer_stopped:
                cleanup_errors.append(
                    "healing-event writer shutdown: "
                    f"{type(event_result).__name__}"
                )
                print(
                    "[MONITOR] Could not shut down healing-event writer: "
                    f"{type(event_result).__name__}.",
                    flush=True,
                )
            elif not event_result["completed"]:
                cleanup_errors.append("healing-event writer did not complete")
                print(
                    "[MONITOR] Healing-event writer did not finish draining; "
                    f"records pending: {event_result['pending_records']}, "
                    f"persistence failures: "
                    f"{event_result.get('failed_records', 0)}.",
                    flush=True,
                )

            writer_stopped, result, interrupted = _run_cleanup_action(
                "health-check writer shutdown",
                lambda: shutdown_health_check_writer(
                    HEALTH_WRITER_SHUTDOWN_TIMEOUT_SECONDS
                )
            )
            interrupted_during_cleanup = (
                interrupted_during_cleanup or interrupted
            )
            if not writer_stopped:
                cleanup_errors.append(
                    "health-check writer shutdown: "
                    f"{type(result).__name__}"
                )
                print(
                    "[MONITOR] Could not shut down health-check writer: "
                    f"{type(result).__name__}.",
                    flush=True,
                )
            elif not result["completed"]:
                print(
                    "[MONITOR] Health-check writer did not finish draining; "
                    f"records pending: {result['pending_records']}, "
                    f"persistence failures: {result.get('failed_records', 0)}.",
                    flush=True,
                )
                cleanup_errors.append("health-check writer did not complete")

        if interrupted_during_cleanup:
            print(
                "[MONITOR] KeyboardInterrupt deferred until shutdown cleanup "
                "completed.",
                flush=True,
            )

        successful_exit = (
            isinstance(active_exception, SystemExit)
            and (
                active_exception.code is None
                or (
                    isinstance(active_exception.code, int)
                    and active_exception.code == 0
                )
            )
        )
        if cleanup_errors and (active_exception is None or successful_exit):
            error = RuntimeError(
                "Monitor shutdown incomplete: " + "; ".join(cleanup_errors)
            )
            if active_exception is None:
                raise error
            raise error from active_exception
        if interrupted_during_cleanup and active_exception is None:
            raise KeyboardInterrupt


def main():
    start_local_shutdown_listener()
    try:
        start_local_controller()
        start_automatic_chaos()
    except BaseException:
        stop_automatic_chaos()
        try:
            stop_local_controller()
        finally:
            stop_local_shutdown_listener()
        raise
    monitor_loop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
