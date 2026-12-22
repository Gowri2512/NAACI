import asyncio
import ast
import http.client
import importlib.util
import json
import os
import socket
import tempfile
import time
import threading
import unittest
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import requests
import dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

with patch.object(dotenv, "load_dotenv", return_value=False):
    from database import events_db
    from evolution import bandit
    from evolution import chaos_engine
    from healing import healer
    from monitor import monitor


class HealthResponseTests(unittest.TestCase):
    def make_response(
        self,
        payload=None,
        json_error=None,
        http_error=None,
        status_code=200,
    ):
        response = Mock()
        response.status_code = status_code
        response.raise_for_status.side_effect = http_error
        if json_error is not None:
            response.json.side_effect = json_error
        else:
            response.json.return_value = payload
        return response

    def check_monitor_health(
        self,
        response=None,
        request_error=None,
        service_name="auth_service",
    ):
        with patch.object(
            monitor.requests,
            "get",
            return_value=response,
            side_effect=request_error,
        ) as get:
            result = monitor.check_service_health(service_name)
        get.assert_called_once_with(
            monitor.SERVICE_HEALTH_URLS[service_name],
            timeout=3,
        )
        return result

    def test_all_services_require_healthy_status_and_matching_service_identity(self):
        self.assertEqual(healer.SERVICE_HEALTH_URLS, monitor.SERVICE_HEALTH_URLS)

        for service_name in sorted(monitor.SERVICES):
            with self.subTest(service=service_name):
                response = self.make_response({
                    "status": "healthy",
                    "service": service_name,
                    "version": "2.0-real",
                })
                status, latency_ms = self.check_monitor_health(
                    response=response,
                    service_name=service_name,
                )
                self.assertEqual(status, "healthy")
                self.assertIsInstance(latency_ms, float)

    def test_monitor_accepts_expected_service_health_response(self):
        response = self.make_response({
            "status": "healthy",
            "service": "auth_service",
            "version": "2.0-real",
        })

        status, latency_ms = self.check_monitor_health(response=response)

        self.assertEqual(status, "healthy")
        self.assertIsInstance(latency_ms, float)

    def test_monitor_rejects_invalid_json(self):
        response = self.make_response(json_error=ValueError("invalid JSON"))

        status, latency_ms = self.check_monitor_health(response=response)

        self.assertEqual(status, "unhealthy")
        self.assertIsInstance(latency_ms, float)

    def test_monitor_rejects_missing_or_unexpected_health_fields(self):
        payloads = (
            {"service": "auth_service"},
            {"status": "degraded", "service": "auth_service"},
            {"status": "healthy", "service": "data_service"},
            ["healthy"],
        )

        for payload in payloads:
            with self.subTest(payload=payload):
                response = self.make_response(payload=payload)
                status, latency_ms = self.check_monitor_health(response=response)
                self.assertEqual(status, "unhealthy")
                self.assertIsInstance(latency_ms, float)

    def test_monitor_rejects_http_errors_and_marks_transport_errors_without_latency(self):
        http_response = self.make_response(
            http_error=requests.HTTPError("server error"),
            status_code=500,
        )
        status, latency_ms = self.check_monitor_health(response=http_response)
        self.assertEqual(status, "unhealthy")
        self.assertIsInstance(latency_ms, float)

        redirect_response = self.make_response(
            payload={"status": "healthy", "service": "auth_service"},
            status_code=302,
        )
        status, latency_ms = self.check_monitor_health(response=redirect_response)
        self.assertEqual(status, "unhealthy")
        self.assertIsInstance(latency_ms, float)

        for error in (requests.Timeout("timeout"), requests.ConnectionError("refused")):
            with self.subTest(error=type(error).__name__):
                status, latency_ms = self.check_monitor_health(request_error=error)
                self.assertEqual(status, "unhealthy")
                self.assertIsNone(latency_ms)

    def test_healer_uses_strict_health_validation(self):
        response = self.make_response(json_error=ValueError("invalid JSON"))

        with patch.object(healer.requests, "get", return_value=response):
            self.assertFalse(healer.service_is_healthy("auth_service"))


class GatewayRealChaosTargetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        gateway_path = (
            Path(__file__).resolve().parents[1]
            / "backend"
            / "api_gateway"
            / "main.py"
        )
        spec = importlib.util.spec_from_file_location(
            "gateway_main_resilience_test",
            gateway_path,
        )
        cls.gateway = importlib.util.module_from_spec(spec)
        with patch.object(dotenv, "load_dotenv", return_value=False):
            spec.loader.exec_module(cls.gateway)

    def test_real_crash_always_targets_user_service(self):
        test_token = "x" * 32
        controller_response = Mock()
        controller_response.json.return_value = {
            "status": "crash_accepted",
            "target": "user_service",
            "request_id": "test-request-id",
            "event_type": "crash_accepted",
        }
        client = MagicMock()
        client.__aenter__.return_value = client
        client.post = AsyncMock(return_value=controller_response)

        with (
            patch.dict(
                os.environ,
                {
                    "REAL_CHAOS_ENABLED": "1",
                    "BREAK_ENABLED": "0",
                    "CHAOS_OPERATOR_EMAILS": "operator@example.com",
                    "CHAOS_CONTROLLER_PORT": "8765",
                    "CHAOS_CONTROLLER_URL": "http://192.168.29.125:8765",
                    "INTERNAL_EVENT_TOKEN": test_token,
                    "AUTO_CHAOS_ENABLED": "0",
                },
            ),
            patch.object(self.gateway, "_last_real_failure", {"t": 0.0}),
            patch.object(
                self.gateway.httpx,
                "AsyncClient",
                return_value=client,
            ) as async_client,
            patch.object(
                self.gateway.random,
                "choice",
                return_value="api_gateway",
            ) as random_choice,
        ):
            result = asyncio.run(
                self.gateway.trigger_real_service_failure(
                    user={"sub": "operator@example.com"}
                )
            )

        async_client.assert_called_once_with(timeout=5)
        client.post.assert_awaited_once_with(
            "http://192.168.29.125:8765/trigger",
            headers={"X-Internal-Event-Token": test_token},
            json={"service_name": "user_service"},
        )
        random_choice.assert_not_called()
        self.assertEqual(result.status_code, 202)
        self.assertEqual(json.loads(result.body)["target"], "user_service")


class RecoveryTimeoutTests(unittest.TestCase):
    class FakeClock:
        def __init__(self, now=0.0):
            self.now = now
            self.sleeps = []

        def monotonic(self):
            return self.now

        def sleep(self, duration):
            self.sleeps.append(duration)
            self.now += duration

    def test_timeout_validation_accepts_finite_values_and_uses_default_when_missing(self):
        self.assertEqual(healer.validate_recovery_timeout("120.5"), 120.5)
        self.assertEqual(healer.validate_recovery_timeout("0.01"), 0.01)
        self.assertEqual(healer.validate_recovery_timeout("300"), 300.0)
        self.assertEqual(
            healer.validate_recovery_timeout(None),
            healer.DEFAULT_RECOVERY_TIMEOUT_SECONDS,
        )
        self.assertEqual(healer.DEFAULT_RECOVERY_TIMEOUT_SECONDS, 60.0)
        self.assertEqual(healer.MIN_RECOVERY_TIMEOUT_SECONDS, 0.01)
        self.assertEqual(healer.MAX_RECOVERY_TIMEOUT_SECONDS, 300.0)

    def test_timeout_validation_rejects_malformed_nonfinite_and_out_of_range_values(self):
        invalid_values = (
            "invalid-config-secret",
            "NaN",
            "inf",
            "-inf",
            "0",
            "0.009",
            "-1",
            "300.01",
        )

        for value in invalid_values:
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "RECOVERY_TIMEOUT_SECONDS") as raised:
                    healer.validate_recovery_timeout(value)
                self.assertNotIn("invalid-config-secret", str(raised.exception))

    def test_invalid_timeout_configuration_does_not_break_module_import(self):
        spec = importlib.util.spec_from_file_location(
            "healer_invalid_config_import",
            healer.__file__,
        )
        module = importlib.util.module_from_spec(spec)

        with patch.dict(os.environ, {"RECOVERY_TIMEOUT_SECONDS": "not-a-number"}):
            spec.loader.exec_module(module)

        self.assertTrue(callable(module.heal_service))
        self.assertTrue(callable(module.validate_recovery_timeout))

    def test_heal_service_rejects_invalid_configuration_before_compose(self):
        with (
            patch.object(healer.os, "getenv", return_value="sensitive-invalid-value"),
            patch.object(healer, "run_compose_command") as compose,
            patch.object(healer, "log_event") as log_event,
            patch.object(healer, "log_line") as log_line,
        ):
            result = healer.heal_service("auth_service", strategy="RESTART")

        self.assertEqual(result, (False, 0))
        compose.assert_not_called()
        log_event.assert_not_called()
        log_line.assert_called_once()
        self.assertNotIn("sensitive-invalid-value", log_line.call_args.args[0])

    def test_health_polling_succeeds_before_deadline_with_capped_probe_timeout(self):
        with (
            patch.object(healer.time, "monotonic", side_effect=[10.0, 10.0, 10.0]),
            patch.object(healer, "service_is_healthy", return_value=True) as probe,
        ):
            self.assertTrue(healer._wait_for_healthy("auth_service", 13.0))

        probe.assert_called_once_with("auth_service", timeout=2.0)

    def test_late_healthy_probe_result_is_rejected(self):
        clock = self.FakeClock()

        def late_healthy_probe(_name, timeout):
            self.assertEqual(timeout, 1.0)
            clock.now += 1.01
            return True

        with (
            patch.object(healer.time, "monotonic", side_effect=clock.monotonic),
            patch.object(
                healer,
                "service_is_healthy",
                side_effect=late_healthy_probe,
            ) as probe,
            patch.object(healer.time, "sleep") as sleep,
        ):
            self.assertFalse(healer._wait_for_healthy("auth_service", 1.0))

        probe.assert_called_once()
        sleep.assert_not_called()

    def test_service_probe_forwards_remaining_budget_as_requests_timeout(self):
        response = Mock()

        with (
            patch.object(healer.requests, "get", return_value=response) as get,
            patch.object(healer, "health_response_is_healthy", return_value=True),
        ):
            self.assertTrue(
                healer.service_is_healthy("auth_service", timeout=0.25)
            )

        get.assert_called_once_with(
            healer.SERVICE_HEALTH_URLS["auth_service"],
            timeout=0.25,
        )

    def test_health_polling_stops_at_deadline_without_a_final_probe(self):
        with (
            patch.object(healer.time, "monotonic", side_effect=[0.0, 2.0]),
            patch.object(healer, "service_is_healthy", return_value=False) as probe,
            patch.object(healer.time, "sleep") as sleep,
        ):
            self.assertFalse(healer._wait_for_healthy("auth_service", 2.0))

        probe.assert_called_once_with("auth_service", timeout=2.0)
        sleep.assert_not_called()

    def test_repeated_health_polling_and_sleep_remain_within_overall_deadline(self):
        clock = self.FakeClock(10.0)
        probe_timeouts = []

        def probe(_name, timeout):
            probe_timeouts.append(timeout)
            clock.now += min(0.6, timeout)
            return False

        with (
            patch.object(healer.time, "monotonic", side_effect=clock.monotonic),
            patch.object(healer.time, "sleep", side_effect=clock.sleep),
            patch.object(healer, "service_is_healthy", side_effect=probe),
        ):
            self.assertFalse(healer._wait_for_healthy("auth_service", 12.5))

        self.assertEqual(len(probe_timeouts), 2)
        self.assertEqual(len(clock.sleeps), 2)
        self.assertEqual(clock.sleeps[0], 1.0)
        self.assertAlmostEqual(clock.sleeps[1], 0.3)
        self.assertAlmostEqual(clock.now, 12.5)
        self.assertTrue(
            all(timeout <= healer.HEALTH_PROBE_TIMEOUT_SECONDS for timeout in probe_timeouts)
        )

    def test_probe_timeout_and_sleep_are_capped_by_remaining_budget(self):
        clock = self.FakeClock(10.0)
        probe_timeouts = []

        def probe(_name, timeout):
            probe_timeouts.append(timeout)
            clock.now += 0.2
            return False

        with (
            patch.object(healer.time, "monotonic", side_effect=clock.monotonic),
            patch.object(healer.time, "sleep", side_effect=clock.sleep),
            patch.object(healer, "service_is_healthy", side_effect=probe),
        ):
            self.assertFalse(healer._wait_for_healthy("auth_service", 10.5))

        self.assertEqual(probe_timeouts, [0.5])
        self.assertEqual(len(clock.sleeps), 1)
        self.assertAlmostEqual(clock.sleeps[0], 0.3)
        self.assertAlmostEqual(clock.now, 10.5)

    def test_tiny_remaining_budget_does_not_start_another_probe(self):
        with (
            patch.object(healer.time, "monotonic", side_effect=[0.0, 0.9995]),
            patch.object(healer, "service_is_healthy", return_value=False) as probe,
            patch.object(healer.time, "sleep") as sleep,
        ):
            self.assertFalse(healer._wait_for_healthy("auth_service", 1.0))

        probe.assert_called_once_with("auth_service", timeout=1.0)
        sleep.assert_not_called()

    def test_deadline_starts_before_compose_and_is_reused_for_polling(self):
        clock = self.FakeClock(100.0)
        compose_calls = []

        def log_event(*_args, **_kwargs):
            clock.now += 3.0

        def compose(action, service_name, timeout):
            compose_calls.append((action, service_name, timeout))
            clock.now += 2.0
            return True, ""

        with (
            patch.object(healer.os, "getenv", return_value="10"),
            patch.object(healer.time, "monotonic", side_effect=clock.monotonic),
            patch.object(healer, "log_event", side_effect=log_event),
            patch.object(healer, "run_compose_command", side_effect=compose),
            patch.object(healer, "_wait_for_healthy", return_value=True) as wait,
            patch.object(healer, "log_line"),
            patch.object(healer.time, "perf_counter", return_value=100.0),
        ):
            result = healer.heal_service(
                "auth_service",
                strategy="RESTART",
                outage_started_at=100.0,
            )

        self.assertEqual(result, (True, 0.0))
        self.assertEqual(compose_calls, [("restart", "auth_service", 7.0)])
        wait.assert_called_once_with("auth_service", 110.0)

    def test_stop_start_does_not_start_after_stop_consumes_deadline(self):
        clock = self.FakeClock(20.0)
        compose_calls = []

        def compose(action, service_name, timeout):
            compose_calls.append((action, service_name, timeout))
            clock.now += 3.1
            return True, ""

        with (
            patch.object(healer.os, "getenv", return_value="3"),
            patch.object(healer.time, "monotonic", side_effect=clock.monotonic),
            patch.object(healer, "run_compose_command", side_effect=compose),
            patch.object(healer, "log_event"),
            patch.object(healer, "log_line") as log_line,
            patch.object(healer.time, "perf_counter", return_value=23.1),
        ):
            result = healer.heal_service(
                "auth_service",
                strategy="STOP_START",
                outage_started_at=20.0,
            )

        self.assertFalse(result[0])
        self.assertEqual(compose_calls, [("stop", "auth_service", 3.0)])
        self.assertTrue(
            any("deadline expired" in call.args[0] for call in log_line.call_args_list)
        )

    def test_expired_deadline_prevents_first_compose_operation(self):
        clock = self.FakeClock(5.0)

        def log_event(*_args, **_kwargs):
            clock.now += 0.02

        with (
            patch.object(healer.os, "getenv", return_value="0.01"),
            patch.object(healer.time, "monotonic", side_effect=clock.monotonic),
            patch.object(healer, "log_event", side_effect=log_event),
            patch.object(healer, "run_compose_command") as compose,
            patch.object(healer, "log_line") as log_line,
            patch.object(healer.time, "perf_counter", return_value=5.02),
        ):
            result = healer.heal_service(
                "auth_service",
                strategy="RESTART",
                outage_started_at=5.0,
            )

        self.assertFalse(result[0])
        compose.assert_not_called()
        self.assertTrue(
            any("deadline expired" in call.args[0] for call in log_line.call_args_list)
        )

    def test_heal_service_preserves_strategy_command_sequences(self):
        expected_operations = {
            "RESTART": ["restart"],
            "STOP_START": ["stop", "start"],
            "RECREATE": ["recreate"],
        }

        for strategy, operations in expected_operations.items():
            with self.subTest(strategy=strategy):
                with (
                    patch.object(healer.os, "getenv", return_value=None),
                    patch.object(
                        healer,
                        "run_compose_command",
                        return_value=(True, ""),
                    ) as compose,
                    patch.object(healer, "_wait_for_healthy", return_value=True) as wait,
                    patch.object(healer, "log_event"),
                    patch.object(healer, "log_line"),
                    patch.object(healer.time, "perf_counter", return_value=1.0),
                    patch.object(healer.time, "monotonic", return_value=100.0),
                ):
                    result = healer.heal_service(
                        "auth_service",
                        strategy=strategy,
                        outage_started_at=0.0,
                    )

                self.assertEqual(result, (True, 1.0))
                self.assertEqual(
                    [call.args[0] for call in compose.call_args_list],
                    operations,
                )
                self.assertTrue(
                    all(call.kwargs["timeout"] == 60.0 for call in compose.call_args_list)
                )
                wait.assert_called_once_with("auth_service", 160.0)


class HealthCheckWriterTests(unittest.TestCase):
    def make_writer(self, session_factory=None, fallback_writer=None, capacity=8):
        writer = events_db.HealthCheckWriter(
            session_factory or Mock(),
            fallback_writer or Mock(),
            queue_capacity=capacity,
        )
        self.addCleanup(writer.shutdown, 2)
        return writer

    def test_successful_database_write_commits_and_closes_one_session(self):
        session = Mock()
        session_factory = Mock(return_value=session)
        fallback = Mock()
        writer = self.make_writer(session_factory, fallback)
        observed_at = datetime(2026, 1, 2, tzinfo=timezone.utc)

        self.assertTrue(
            writer.submit(
                "auth_service",
                "healthy",
                1.25,
                observed_at=observed_at,
            )
        )
        result = writer.shutdown(2)

        self.assertEqual(
            result,
            {"completed": True, "pending_records": 0, "failed_records": 0},
        )
        session_factory.assert_called_once_with()
        row = session.add.call_args.args[0]
        self.assertIsInstance(row, events_db.HealthCheck)
        self.assertEqual(row.timestamp, observed_at)
        self.assertEqual(row.service_name, "auth_service")
        self.assertEqual(row.status, "healthy")
        self.assertEqual(row.latency_ms, 1.25)
        session.commit.assert_called_once_with()
        session.rollback.assert_not_called()
        session.close.assert_called_once_with()
        fallback.assert_not_called()
        self.assertEqual(
            writer.diagnostics()["committed_count"],
            1,
        )

    def test_database_failure_rolls_back_and_falls_back_once(self):
        session = Mock()
        session.commit.side_effect = RuntimeError("dummy sensitive text")
        fallback = Mock()
        writer = self.make_writer(Mock(return_value=session), fallback)

        self.assertTrue(writer.submit("auth_service", "unhealthy", None))
        result = writer.shutdown(2)

        self.assertTrue(result["completed"])
        self.assertEqual(result["failed_records"], 0)
        session.commit.assert_called_once_with()
        session.rollback.assert_called_once_with()
        session.close.assert_called_once_with()
        fallback.assert_called_once()
        diagnostics = writer.diagnostics()
        self.assertEqual(diagnostics["database_failure_count"], 1)
        self.assertEqual(diagnostics["fallback_success_count"], 1)
        self.assertEqual(
            diagnostics["last_error_category"],
            "database_write_failed",
        )

    def test_queue_full_drops_reading_without_blocking_or_fallback_io(self):
        commit_entered = threading.Event()
        release_commit = threading.Event()
        fallback_entered = threading.Event()
        release_fallback = threading.Event()
        first_session = Mock()

        def blocked_commit():
            commit_entered.set()
            release_commit.wait(2)

        def blocked_fallback(_record):
            fallback_entered.set()
            release_fallback.wait(2)

        first_session.commit.side_effect = blocked_commit
        session_factory = Mock(return_value=first_session)
        created_threads = []
        real_thread = threading.Thread

        def make_thread(*args, **kwargs):
            thread = real_thread(*args, **kwargs)
            created_threads.append(thread)
            return thread

        writer = events_db.HealthCheckWriter(
            session_factory,
            blocked_fallback,
            queue_capacity=1,
            thread_factory=make_thread,
        )
        self.addCleanup(release_commit.set)
        self.addCleanup(release_fallback.set)
        self.addCleanup(writer.shutdown, 2)

        self.assertTrue(writer.submit("auth_service", "healthy", 1.0))
        self.assertTrue(commit_entered.wait(1))
        self.assertTrue(writer.submit("data_service", "healthy", 2.0))
        submit_results = []
        overflow_submitter = threading.Thread(
            target=lambda: submit_results.append(
                writer.submit("user_service", "unhealthy", None)
            )
        )
        overflow_submitter.start()
        overflow_submitter.join(1)
        if overflow_submitter.is_alive():
            release_fallback.set()
            overflow_submitter.join(2)
        self.assertFalse(overflow_submitter.is_alive())
        self.assertEqual(submit_results, [False])
        self.assertFalse(fallback_entered.is_set())

        diagnostics = writer.diagnostics()
        self.assertEqual(diagnostics["pending_queue_count"], 1)
        self.assertEqual(diagnostics["queue_full_count"], 1)
        self.assertEqual(diagnostics["dropped_count"], 1)
        self.assertEqual(diagnostics["persistence_failure_count"], 1)
        self.assertEqual(len(created_threads), 1)

        release_commit.set()
        result = writer.shutdown(2)
        self.assertFalse(result["completed"])
        self.assertEqual(result["pending_records"], 0)
        self.assertEqual(result["failed_records"], 1)

    def test_worker_start_failure_drops_reading_without_fallback_io(self):
        fallback = Mock()
        writer = events_db.HealthCheckWriter(
            Mock(),
            fallback,
            thread_factory=Mock(side_effect=RuntimeError("secret text")),
        )

        with patch("builtins.print"):
            self.assertFalse(writer.submit("auth_service", "healthy", 1.0))

        result = writer.shutdown(1)
        self.assertFalse(result["completed"])
        self.assertEqual(result["failed_records"], 1)
        self.assertEqual(writer.diagnostics()["dropped_count"], 1)
        fallback.assert_not_called()

    def test_fallback_failure_is_counted_and_does_not_print_exception_text(self):
        session = Mock()
        session.commit.side_effect = RuntimeError("dummy secret text")
        fallback = Mock(side_effect=OSError("dummy path and secret text"))
        writer = self.make_writer(Mock(return_value=session), fallback)

        with patch("builtins.print") as output:
            self.assertTrue(writer.submit("auth_service", "unhealthy", None))
            result = writer.shutdown(2)

        diagnostics = writer.diagnostics()
        self.assertFalse(result["completed"])
        self.assertEqual(result["failed_records"], 1)
        self.assertEqual(diagnostics["database_failure_count"], 1)
        self.assertEqual(diagnostics["fallback_failure_count"], 1)
        self.assertEqual(diagnostics["persistence_failure_count"], 1)
        self.assertEqual(
            diagnostics["last_error_category"],
            "fallback_write_failed",
        )
        self.assertNotIn("secret text", repr(output.call_args_list))

    def test_thread_safe_counters_and_single_lazy_worker(self):
        created_threads = []
        real_thread = threading.Thread

        def make_thread(*args, **kwargs):
            thread = real_thread(*args, **kwargs)
            created_threads.append(thread)
            return thread

        writer = events_db.HealthCheckWriter(
            lambda: Mock(),
            Mock(),
            queue_capacity=32,
            thread_factory=make_thread,
        )
        self.addCleanup(writer.shutdown, 2)

        callers = [
            threading.Thread(
                target=writer.submit,
                args=("auth_service", "healthy", 1.0),
            )
            for _ in range(20)
        ]
        for caller in callers:
            caller.start()
        for caller in callers:
            caller.join()

        self.assertTrue(writer.shutdown(2)["completed"])
        diagnostics = writer.diagnostics()
        self.assertEqual(diagnostics["submitted_count"], 20)
        self.assertEqual(diagnostics["committed_count"], 20)
        self.assertEqual(diagnostics["database_failure_count"], 0)
        self.assertEqual(len(created_threads), 1)
        self.assertFalse(created_threads[0].daemon)

    def test_health_fallback_uses_temporary_jsonl_path_and_observation_time(self):
        observed_at = datetime(2026, 2, 3, 4, 5, tzinfo=timezone.utc)
        session = Mock()
        session.commit.side_effect = RuntimeError("dummy database failure")

        with tempfile.TemporaryDirectory() as temp_dir:
            fallback_path = Path(temp_dir) / "health-events.jsonl"
            with patch.object(events_db, "FALLBACK_LOG", str(fallback_path)):
                writer = self.make_writer(
                    Mock(return_value=session),
                    events_db._append_health_check_fallback,
                )
                self.assertTrue(
                    writer.submit(
                        "data_service",
                        "unhealthy",
                        None,
                        observed_at=observed_at,
                    )
                )
                self.assertTrue(writer.shutdown(2)["completed"])

            record = json.loads(fallback_path.read_text(encoding="utf-8"))

        self.assertEqual(record["record_type"], "health_check")
        self.assertEqual(record["service_name"], "data_service")
        self.assertEqual(record["timestamp"], observed_at.isoformat())

    def test_shutdown_drains_queued_records_before_returning(self):
        entered = threading.Event()
        release = threading.Event()
        first_session = Mock()

        def blocked_commit():
            entered.set()
            release.wait(2)

        first_session.commit.side_effect = blocked_commit
        writer = self.make_writer(
            Mock(return_value=first_session),
            Mock(),
            capacity=2,
        )
        self.addCleanup(release.set)

        writer.submit("auth_service", "healthy", 1.0)
        self.assertTrue(entered.wait(1))
        writer.submit("data_service", "healthy", 2.0)

        shutdown_results = []
        shutdown_thread = threading.Thread(
            target=lambda: shutdown_results.append(writer.shutdown(2))
        )
        shutdown_thread.start()
        release.set()
        shutdown_thread.join(2)

        self.assertFalse(shutdown_thread.is_alive())
        self.assertEqual(
            shutdown_results,
            [{"completed": True, "pending_records": 0, "failed_records": 0}],
        )
        self.assertEqual(writer.diagnostics()["committed_count"], 2)

    def test_shutdown_timeout_reports_queued_and_in_flight_records(self):
        entered = threading.Event()
        release = threading.Event()
        session = Mock()

        def blocked_commit():
            entered.set()
            release.wait(2)

        session.commit.side_effect = blocked_commit
        writer = self.make_writer(Mock(return_value=session), Mock(), capacity=2)
        self.addCleanup(release.set)

        writer.submit("auth_service", "healthy", 1.0)
        self.assertTrue(entered.wait(1))
        writer.submit("data_service", "healthy", 2.0)

        timed_out = writer.shutdown(0.01)
        self.assertFalse(timed_out["completed"])
        self.assertEqual(timed_out["pending_records"], 2)
        self.assertEqual(timed_out["failed_records"], 0)

        release.set()
        self.assertEqual(
            writer.shutdown(2),
            {"completed": True, "pending_records": 0, "failed_records": 0},
        )

    def test_shutdown_is_idempotent_and_late_submission_is_reported(self):
        fallback = Mock()
        writer = self.make_writer(fallback_writer=fallback)

        self.assertEqual(
            writer.shutdown(1),
            {
                "completed": True,
                "pending_records": 0,
                "failed_records": 0,
            },
        )
        self.assertEqual(
            writer.shutdown(1),
            {
                "completed": True,
                "pending_records": 0,
                "failed_records": 0,
            },
        )
        self.assertFalse(writer.submit("auth_service", "healthy", 1.0))
        self.assertIsNone(writer._thread)
        diagnostics = writer.diagnostics()
        self.assertEqual(diagnostics["submitted_count"], 1)
        self.assertEqual(diagnostics["dropped_count"], 1)
        self.assertEqual(diagnostics["persistence_failure_count"], 1)
        self.assertEqual(diagnostics["last_error_category"], "writer_closed")
        fallback.assert_not_called()

    def test_concurrent_shutdown_and_submission_accepts_or_reports_once(self):
        session = Mock()
        fallback = Mock()
        writer = self.make_writer(
            Mock(return_value=session),
            fallback,
        )
        start = threading.Barrier(3)
        submit_results = []
        shutdown_results = []

        def submit():
            start.wait()
            submit_results.append(
                writer.submit("auth_service", "healthy", 1.0)
            )

        def shutdown():
            start.wait()
            shutdown_results.append(writer.shutdown(2))

        submit_thread = threading.Thread(target=submit)
        shutdown_thread = threading.Thread(target=shutdown)
        submit_thread.start()
        shutdown_thread.start()
        start.wait()
        submit_thread.join(3)
        shutdown_thread.join(3)

        self.assertFalse(submit_thread.is_alive())
        self.assertFalse(shutdown_thread.is_alive())
        diagnostics = writer.diagnostics()
        if submit_results == [True]:
            self.assertEqual(diagnostics["committed_count"], 1)
            self.assertEqual(diagnostics["dropped_count"], 0)
            self.assertTrue(shutdown_results[0]["completed"])
        else:
            self.assertEqual(submit_results, [False])
            self.assertEqual(diagnostics["committed_count"], 0)
            self.assertEqual(diagnostics["dropped_count"], 1)
        self.assertEqual(diagnostics["persistence_failure_count"], int(submit_results == [False]))
        fallback.assert_not_called()

    def test_unexpected_worker_termination_is_not_a_successful_drain(self):
        session = Mock()
        session.commit.side_effect = SystemExit(1)
        fallback = Mock()
        writer = self.make_writer(Mock(return_value=session), fallback)

        with patch.object(threading, "excepthook"):
            self.assertTrue(writer.submit("auth_service", "healthy", 1.0))
            result = writer.shutdown(2)

        self.assertFalse(result["completed"])
        self.assertEqual(result["pending_records"], 0)
        self.assertEqual(result["failed_records"], 1)
        self.assertEqual(session.rollback.call_count, 1)
        self.assertEqual(session.close.call_count, 1)
        fallback.assert_not_called()
        diagnostics = writer.diagnostics()
        self.assertEqual(diagnostics["worker_status"], "failed")
        self.assertEqual(diagnostics["persistence_failure_count"], 1)
        self.assertEqual(
            diagnostics["last_error_category"],
            "worker_interrupted",
        )

    def test_healing_events_use_the_tracked_writer_and_bandit_is_synchronous(self):
        with patch.object(events_db, "_healing_event_writer") as writer:
            events_db.log_event("auth_service", "heal_attempt")
        writer.submit.assert_called_once_with(
            "auth_service",
            "heal_attempt",
            strategy=None,
            recovery_time_seconds=None,
            healing_duration_seconds=None,
            detail=None,
        )

        with (
            patch.object(events_db, "SessionLocal", side_effect=RuntimeError),
            patch.object(events_db, "_append_fallback_event"),
            patch("builtins.print"),
        ):
            result = events_db.log_bandit_event("select", "RESTART", 0.5, 0)

        self.assertIs(result, False)


class HealingEventWriterTests(unittest.TestCase):
    def create_test_session_factory(self):
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        events_db.HealingEvent.__table__.create(engine)
        self.addCleanup(engine.dispose)
        return sessionmaker(bind=engine)

    def make_writer(self, session_factory, fallback_writer, **kwargs):
        writer = events_db.HealingEventWriter(
            session_factory,
            fallback_writer,
            **kwargs,
        )
        self.addCleanup(writer.shutdown, 2)
        return writer

    def test_event_is_persisted_and_non_daemon_writer_drains(self):
        session_factory = self.create_test_session_factory()
        fallback = Mock(return_value=True)
        created_threads = []
        real_thread = threading.Thread

        def make_thread(*args, **kwargs):
            thread = real_thread(*args, **kwargs)
            created_threads.append(thread)
            return thread

        writer = self.make_writer(
            session_factory,
            fallback,
            thread_factory=make_thread,
        )

        self.assertTrue(
            writer.submit(
                "auth_service",
                "heal_attempt",
                strategy="RESTART",
                recovery_time_seconds=12.4,
                healing_duration_seconds=1.25,
                detail="recovery started",
            )
        )
        result = writer.shutdown(2)

        self.assertTrue(result["completed"])
        self.assertEqual(len(created_threads), 1)
        self.assertFalse(created_threads[0].daemon)
        session = session_factory()
        try:
            event = session.query(events_db.HealingEvent).one()
        finally:
            session.close()
        self.assertEqual(event.service_name, "auth_service")
        self.assertEqual(event.event_type, "heal_attempt")
        self.assertEqual(event.strategy, "RESTART")
        self.assertEqual(float(event.recovery_time_seconds), 12.4)
        self.assertEqual(float(event.healing_duration_seconds), 1.25)
        self.assertEqual(event.detail, "recovery started")
        fallback.assert_not_called()

    def test_queue_full_rejects_without_blocking_or_fallback_io(self):
        session_factory = self.create_test_session_factory()
        entered_commit = threading.Event()
        release_commit = threading.Event()
        fallback_entered = threading.Event()
        release_fallback = threading.Event()
        first_session = True

        def blocked_session_factory():
            nonlocal first_session
            session = session_factory()
            if first_session:
                first_session = False
                commit = session.commit

                def blocked_commit():
                    entered_commit.set()
                    release_commit.wait(2)
                    commit()

                session.commit = blocked_commit
            return session

        def blocked_fallback(_record):
            fallback_entered.set()
            release_fallback.wait(2)
            return True

        writer = self.make_writer(
            blocked_session_factory,
            blocked_fallback,
            queue_capacity=1,
        )
        self.addCleanup(release_commit.set)
        self.addCleanup(release_fallback.set)

        self.assertTrue(writer.submit("auth_service", "heal_attempt"))
        self.assertTrue(entered_commit.wait(2))
        self.assertTrue(writer.submit("user_service", "heal_success"))

        submit_results = []
        overflow_submitter = threading.Thread(
            target=lambda: submit_results.append(
                writer.submit("data_service", "failure_detected")
            )
        )
        overflow_submitter.start()
        overflow_submitter.join(1)
        if overflow_submitter.is_alive():
            release_fallback.set()
            overflow_submitter.join(2)

        self.assertFalse(overflow_submitter.is_alive())
        self.assertEqual(submit_results, [False])
        self.assertFalse(fallback_entered.is_set())
        diagnostics = writer.diagnostics()
        self.assertEqual(diagnostics["queue_full_count"], 1)
        self.assertEqual(diagnostics["rejected_count"], 1)
        self.assertEqual(diagnostics["persistence_failure_count"], 1)

        release_commit.set()
        result = writer.shutdown(2)
        self.assertFalse(result["completed"])
        self.assertEqual(result["pending_records"], 0)
        self.assertEqual(result["failed_records"], 1)
        session = session_factory()
        try:
            events = (
                session.query(events_db.HealingEvent)
                .order_by(events_db.HealingEvent.id)
                .all()
            )
        finally:
            session.close()
        self.assertEqual(
            [event.event_type for event in events],
            ["heal_attempt", "heal_success"],
        )

    def test_worker_start_failure_rejects_without_fallback_io(self):
        fallback = Mock()
        writer = self.make_writer(
            Mock(),
            fallback,
            thread_factory=Mock(side_effect=RuntimeError("secret text")),
        )

        with patch("builtins.print") as output:
            self.assertFalse(writer.submit("auth_service", "heal_attempt"))

        result = writer.shutdown(1)
        self.assertFalse(result["completed"])
        self.assertEqual(result["failed_records"], 1)
        self.assertEqual(writer.diagnostics()["rejected_count"], 1)
        fallback.assert_not_called()
        self.assertNotIn("secret text", repr(output.call_args_list))

    def test_database_failure_uses_fallback_and_reports_sanitized_error(self):
        session_factory = self.create_test_session_factory()
        session = session_factory()
        session.rollback = Mock(wraps=session.rollback)
        session.commit = Mock(side_effect=RuntimeError("sensitive test text"))

        with tempfile.TemporaryDirectory() as temp_dir:
            fallback_path = Path(temp_dir) / "events.jsonl"
            with patch.object(events_db, "FALLBACK_LOG", str(fallback_path)):
                writer = self.make_writer(
                    lambda: session,
                    events_db._append_fallback_event,
                )
                with patch("builtins.print") as output:
                    self.assertTrue(
                        writer.submit(
                            "user_service",
                            "heal_success",
                            recovery_time_seconds=30.0,
                            healing_duration_seconds=3.5,
                        )
                    )
                    result = writer.shutdown(2)

                self.assertTrue(result["completed"])
                record = json.loads(
                    fallback_path.read_text(encoding="utf-8")
                )

        self.assertEqual(record["record_type"], "healing_event")
        self.assertEqual(record["service_name"], "user_service")
        self.assertEqual(record["event_type"], "heal_success")
        self.assertEqual(record["recovery_time_seconds"], 30.0)
        self.assertEqual(record["healing_duration_seconds"], 3.5)
        self.assertEqual(session.rollback.call_count, 1)
        self.assertNotIn("sensitive test text", repr(output.call_args_list))
        session.close()

    def test_fallback_failure_is_reported_without_raising_from_submit(self):
        writer = self.make_writer(
            Mock(side_effect=RuntimeError("database failure")),
            Mock(side_effect=OSError("sensitive fallback text")),
        )

        with patch("builtins.print") as output:
            self.assertTrue(writer.submit("data_service", "failure_detected"))
            result = writer.shutdown(2)

        self.assertFalse(result["completed"])
        self.assertEqual(result["failed_records"], 1)
        self.assertEqual(
            writer.diagnostics()["last_error_category"],
            "fallback_write_failed",
        )
        self.assertNotIn("sensitive fallback text", repr(output.call_args_list))

    def test_shutdown_waits_for_queued_events_to_finish(self):
        session_factory = self.create_test_session_factory()
        entered_commit = threading.Event()
        release_commit = threading.Event()
        original_factory = session_factory
        first_session = True

        def blocked_session_factory():
            nonlocal first_session
            session = original_factory()
            if first_session:
                first_session = False
                commit = session.commit

                def blocked_commit():
                    entered_commit.set()
                    release_commit.wait(2)
                    commit()

                session.commit = blocked_commit
            return session

        writer = self.make_writer(
            blocked_session_factory,
            Mock(return_value=True),
        )
        self.addCleanup(release_commit.set)
        self.assertTrue(writer.submit("auth_service", "heal_attempt"))
        self.assertTrue(entered_commit.wait(2))
        self.assertTrue(writer.submit("user_service", "heal_success"))

        shutdown_results = []
        shutdown_thread = threading.Thread(
            target=lambda: shutdown_results.append(writer.shutdown(3))
        )
        shutdown_thread.start()
        time.sleep(0.05)
        self.assertTrue(shutdown_thread.is_alive())

        release_commit.set()
        shutdown_thread.join(3)
        self.assertFalse(shutdown_thread.is_alive())
        self.assertTrue(shutdown_results[0]["completed"])

        session = session_factory()
        try:
            events = (
                session.query(events_db.HealingEvent)
                .order_by(events_db.HealingEvent.id)
                .all()
            )
        finally:
            session.close()
        self.assertEqual(
            [event.event_type for event in events],
            ["heal_attempt", "heal_success"],
        )


class ControllerValidationTests(unittest.TestCase):
    def setUp(self):
        with chaos_engine._controller_work_condition:
            chaos_engine._controller_shutdown_requested.clear()
            chaos_engine._crashes_in_progress.clear()
            chaos_engine._controller_request_threads.clear()
            chaos_engine._crash_workers.clear()
            chaos_engine._active_crash_operations.clear()
            chaos_engine._last_manual_crash_at = None

    def test_peer_checks_report_address_and_token_results_separately(self):
        token = "x" * 32
        _address, network = chaos_engine.validate_controller_config(
            "192.168.29.125",
            "192.168.29.125/32",
            token,
        )

        self.assertEqual(
            chaos_engine._controller_peer_check_results(
                "192.168.29.125",
                token,
                network,
                token,
            ),
            (True, True),
        )
        self.assertEqual(
            chaos_engine._controller_peer_check_results(
                "192.168.29.126",
                token,
                network,
                token,
            ),
            (False, True),
        )
        self.assertEqual(
            chaos_engine._controller_peer_check_results(
                "192.168.29.125",
                "wrong",
                network,
                token,
            ),
            (True, False),
        )

    def test_accepts_a_specific_private_interface_and_subnet(self):
        address, network = chaos_engine.validate_controller_config(
            "192.168.65.1",
            "192.168.65.0/24",
            "x" * 32,
        )

        self.assertEqual(address, "192.168.65.1")
        self.assertEqual(str(network), "192.168.65.0/24")
        self.assertTrue(
            chaos_engine.validate_controller_peer(
                "192.168.65.12",
                "x" * 32,
                network,
                "x" * 32,
            )
        )
        self.assertFalse(
            chaos_engine.validate_controller_peer(
                "10.0.0.5",
                "x" * 32,
                network,
                "x" * 32,
            )
        )
        self.assertFalse(
            chaos_engine.validate_controller_peer(
                "192.168.65.12",
                "wrong",
                network,
                "x" * 32,
            )
        )
        self.assertFalse(
            chaos_engine.validate_controller_peer(
                "not-an-ip",
                "x" * 32,
                network,
                "x" * 32,
            )
        )
        self.assertFalse(
            chaos_engine.validate_controller_peer(
                "192.168.65.12",
                None,
                network,
                "x" * 32,
            )
        )

    def test_accepts_exact_private_peer_and_rejects_a_different_peer(self):
        _address, network = chaos_engine.validate_controller_config(
            "192.168.65.1",
            "192.168.65.12/32",
            "x" * 32,
        )

        self.assertEqual(str(network), "192.168.65.12/32")
        self.assertTrue(
            chaos_engine.validate_controller_peer(
                "192.168.65.12",
                "x" * 32,
                network,
                "x" * 32,
            )
        )
        self.assertFalse(
            chaos_engine.validate_controller_peer(
                "192.168.65.13",
                "x" * 32,
                network,
                "x" * 32,
            )
        )

    def test_rejects_wildcard_loopback_broad_public_malformed_ipv6_and_short_token(self):
        invalid_configs = [
            ("0.0.0.0", "192.168.65.0/24", "x" * 32),
            ("127.0.0.1", "192.168.65.0/24", "x" * 32),
            ("192.168.65.1", "10.0.0.0/8", "x" * 32),
            ("192.168.65.1", "127.0.0.1/32", "x" * 32),
            ("192.168.65.1", "8.8.8.0/24", "x" * 32),
            ("192.168.65.1", "192.168.65.1/24", "x" * 32),
            ("192.168.65.1", "fd00::/64", "x" * 32),
            ("192.168.65.1", "192.168.65.0/24", "short"),
            ("", "192.168.65.0/24", "x" * 32),
        ]

        for config in invalid_configs:
            with self.subTest(config=config):
                with self.assertRaises(ValueError):
                    chaos_engine.validate_controller_config(*config)

    def test_controller_rejects_duplicate_pending_crash_requests(self):
        created_threads = []

        class FakeThread:
            def __init__(self, *args, **kwargs):
                created_threads.append(self)

            def start(self):
                return None

        with chaos_engine._crash_state_lock:
            chaos_engine._crashes_in_progress.clear()
            chaos_engine._last_manual_crash_at = None

        try:
            with (
                patch.object(chaos_engine, "service_is_healthy", return_value=True),
                patch.object(chaos_engine, "_chaos_event") as event,
                patch.object(chaos_engine.threading, "Thread", FakeThread),
            ):
                accepted, request_id, reason, _retry_after = chaos_engine.schedule_real_failure(
                    "api_gateway",
                    source="manual",
                    delay_seconds=3,
                )
                duplicate, duplicate_id, duplicate_reason, _duplicate_retry = chaos_engine.schedule_real_failure(
                    "user_service",
                    source="manual",
                    delay_seconds=3,
                )

            self.assertTrue(accepted)
            self.assertTrue(request_id)
            self.assertIsNone(reason)
            self.assertFalse(duplicate)
            self.assertIsNone(duplicate_id)
            self.assertEqual(duplicate_reason, "in_progress")
            self.assertEqual(len(created_threads), 1)
            self.assertEqual(
                [call.args[1] for call in event.call_args_list],
                ["crash_accepted"],
            )
        finally:
            with chaos_engine._controller_work_condition:
                chaos_engine._crashes_in_progress.clear()
                chaos_engine._crash_workers.clear()
                chaos_engine._active_crash_operations.clear()
                chaos_engine._last_manual_crash_at = None

    def test_controller_requests_are_rejected_after_shutdown_begins(self):
        chaos_engine.request_controller_shutdown()

        self.assertFalse(chaos_engine.controller_accepting_requests())
        with (
            patch.object(chaos_engine, "service_is_healthy") as service_is_healthy,
            patch.object(chaos_engine, "_chaos_event"),
        ):
            accepted, _request_id, reason, _retry_after = (
                chaos_engine.schedule_real_failure("api_gateway")
            )

        self.assertFalse(accepted)
        self.assertEqual(reason, "controller_shutting_down")
        service_is_healthy.assert_not_called()

    def test_request_acceptance_racing_shutdown_is_rejected(self):
        health_check_started = threading.Event()
        finish_health_check = threading.Event()
        result = []
        real_thread = threading.Thread

        def wait_for_health_check(_name):
            health_check_started.set()
            if not finish_health_check.wait(2):
                raise AssertionError("test did not release the health check")
            return True

        with (
            patch.object(
                chaos_engine,
                "service_is_healthy",
                side_effect=wait_for_health_check,
            ),
            patch.object(chaos_engine, "_chaos_event"),
            patch.object(chaos_engine, "trigger_real_failure") as trigger,
        ):
            scheduler = real_thread(
                target=lambda: result.append(
                    chaos_engine.schedule_real_failure("api_gateway")
                )
            )
            scheduler.start()
            self.assertTrue(health_check_started.wait(2))

            chaos_engine.request_controller_shutdown()
            finish_health_check.set()
            scheduler.join(2)

        self.assertFalse(scheduler.is_alive())
        self.assertEqual(result[0][0], False)
        self.assertEqual(result[0][2], "controller_shutting_down")
        trigger.assert_not_called()
        self.assertFalse(chaos_engine._crash_workers)

    def test_shutdown_intent_is_set_while_compose_condition_is_occupied(self):
        intent_set = threading.Event()
        release_shutdown = threading.Event()
        real_thread = threading.Thread

        def request_shutdown():
            chaos_engine.request_controller_shutdown()
            intent_set.set()
            release_shutdown.wait(2)

        with chaos_engine._controller_work_condition:
            shutdown_thread = real_thread(target=request_shutdown)
            shutdown_thread.start()
            self.assertTrue(intent_set.wait(1))
            self.assertTrue(chaos_engine._controller_shutdown_requested.is_set())
            self.assertFalse(chaos_engine.controller_accepting_requests())
            release_shutdown.set()
            shutdown_thread.join(2)

        self.assertFalse(shutdown_thread.is_alive())

    def test_shutdown_intent_rejects_new_crash_operation_before_health_probe(self):
        chaos_engine.request_controller_shutdown()
        with (
            patch.object(chaos_engine, "service_is_healthy") as health_check,
            patch.object(chaos_engine, "run_compose_command") as compose_command,
        ):
            result = chaos_engine.trigger_real_failure("api_gateway")

        self.assertEqual(result, (False, "Controller is shutting down"))
        health_check.assert_not_called()
        compose_command.assert_not_called()

    def test_concurrent_controller_shutdown_requests_are_idempotent(self):
        real_thread = threading.Thread
        barrier = threading.Barrier(5)
        requests = [
            real_thread(
                target=lambda: (
                    barrier.wait(),
                    chaos_engine.request_controller_shutdown(),
                )
            )
            for _ in range(5)
        ]

        for request in requests:
            request.start()
        for request in requests:
            request.join(2)

        self.assertTrue(all(not request.is_alive() for request in requests))
        self.assertTrue(chaos_engine._controller_shutdown_requested.is_set())
        self.assertFalse(chaos_engine.controller_accepting_requests())

    def test_shutdown_during_crash_health_check_prevents_compose_start(self):
        health_check_started = threading.Event()
        finish_health_check = threading.Event()
        result = []
        real_thread = threading.Thread

        def wait_for_health_check(_name):
            health_check_started.set()
            if not finish_health_check.wait(2):
                raise AssertionError("test did not release the health check")
            return True

        with (
            patch.object(
                chaos_engine,
                "service_is_healthy",
                side_effect=wait_for_health_check,
            ),
            patch.object(chaos_engine, "_chaos_event"),
            patch.object(chaos_engine, "run_compose_command") as compose_command,
        ):
            trigger = real_thread(
                target=lambda: result.append(
                    chaos_engine.trigger_real_failure("api_gateway")
                )
            )
            trigger.start()
            self.assertTrue(health_check_started.wait(2))

            chaos_engine.request_controller_shutdown()
            finish_health_check.set()
            trigger.join(2)

        self.assertFalse(trigger.is_alive())
        self.assertEqual(result, [(False, "Controller is shutting down")])
        compose_command.assert_not_called()
        self.assertFalse(chaos_engine._active_crash_operations)

    def test_shutdown_waits_for_crash_operation_already_started(self):
        compose_started = threading.Event()
        finish_compose = threading.Event()
        shutdown_started = threading.Event()
        shutdown_finished = threading.Event()
        result = []
        real_thread = threading.Thread

        def blocked_compose(*_args):
            compose_started.set()
            if not finish_compose.wait(2):
                raise AssertionError("test did not release the mocked Compose call")
            return True, "mocked"

        def stop_controller():
            shutdown_started.set()
            chaos_engine.request_controller_shutdown()
            shutdown_finished.set()

        with (
            patch.object(chaos_engine, "service_is_healthy", return_value=True),
            patch.object(chaos_engine, "_chaos_event"),
            patch.object(
                chaos_engine,
                "run_compose_command",
                side_effect=blocked_compose,
            ) as compose_command,
        ):
            operation = real_thread(
                target=lambda: result.append(
                    chaos_engine.trigger_real_failure("api_gateway")
                )
            )
            operation.start()
            self.assertTrue(compose_started.wait(2))

            stopper = real_thread(target=stop_controller)
            stopper.start()
            self.assertTrue(shutdown_started.wait(2))
            self.assertTrue(
                chaos_engine._controller_shutdown_requested.wait(0.2)
            )
            self.assertTrue(shutdown_finished.is_set())
            self.assertTrue(operation.is_alive())

            finish_compose.set()
            operation.join(2)
            stopper.join(2)

        self.assertFalse(operation.is_alive())
        self.assertFalse(stopper.is_alive())
        self.assertEqual(result, [(True, "Failure triggered")])
        self.assertTrue(shutdown_finished.is_set())
        compose_command.assert_called_once_with("kill", "api_gateway")
        self.assertFalse(chaos_engine._active_crash_operations)

    def test_shutdown_drains_an_accepted_crash_worker(self):
        trigger_entered = threading.Event()
        finish_trigger = threading.Event()
        stop_started = threading.Event()
        stop_finished = threading.Event()
        real_thread = threading.Thread

        def wait_for_trigger(*_args, **_kwargs):
            trigger_entered.set()
            if not finish_trigger.wait(2):
                raise AssertionError("test did not release the accepted worker")
            return False, "test operation completed"

        def stop_controller():
            stop_started.set()
            chaos_engine.stop_local_controller()
            stop_finished.set()

        with (
            patch.object(chaos_engine, "service_is_healthy", return_value=True),
            patch.object(chaos_engine, "_chaos_event"),
            patch.object(
                chaos_engine,
                "trigger_real_failure",
                side_effect=wait_for_trigger,
            ),
            patch.object(chaos_engine, "run_compose_command") as compose_command,
        ):
            accepted, request_id, reason, _retry_after = (
                chaos_engine.schedule_real_failure("api_gateway")
            )
            self.assertTrue(accepted)
            self.assertTrue(request_id)
            self.assertIsNone(reason)
            self.assertTrue(trigger_entered.wait(2))

            chaos_engine.request_controller_shutdown()
            stopper = real_thread(target=stop_controller)
            stopper.start()
            self.assertTrue(stop_started.wait(2))
            self.assertFalse(stop_finished.wait(0.05))

            finish_trigger.set()
            stopper.join(2)

        self.assertFalse(stopper.is_alive())
        self.assertTrue(stop_finished.is_set())
        self.assertFalse(chaos_engine._crash_workers)
        self.assertFalse(chaos_engine._crashes_in_progress)
        compose_command.assert_not_called()

    def test_worker_registration_is_atomic_with_shutdown_and_drain(self):
        real_thread = threading.Thread
        start_entered = threading.Event()
        allow_start = threading.Event()
        shutdown_started = threading.Event()
        shutdown_finished = threading.Event()
        result = []
        created_threads = []

        class GatedThread:
            def __init__(self, target, args=(), kwargs=None, daemon=None, **_options):
                self._thread = real_thread(
                    target=target,
                    args=args,
                    kwargs=kwargs or {},
                    daemon=daemon,
                )
                created_threads.append(self)

            def start(self):
                start_entered.set()
                if not allow_start.wait(2):
                    raise AssertionError("test did not release worker startup")
                self._thread.start()

        def shutdown_and_drain():
            shutdown_started.set()
            chaos_engine.stop_local_controller()
            shutdown_finished.set()

        with (
            patch.object(chaos_engine, "service_is_healthy", return_value=True),
            patch.object(chaos_engine, "_chaos_event"),
            patch.object(chaos_engine, "trigger_real_failure") as trigger,
            patch.object(chaos_engine.threading, "Thread", GatedThread),
        ):
            scheduler = real_thread(
                target=lambda: result.append(
                    chaos_engine.schedule_real_failure(
                        "api_gateway",
                        delay_seconds=60,
                    )
                )
            )
            scheduler.start()
            self.assertTrue(start_entered.wait(2))

            stopper = real_thread(target=shutdown_and_drain)
            stopper.start()
            self.assertTrue(shutdown_started.wait(2))
            allow_start.set()
            scheduler.join(2)
            stopper.join(2)

        self.assertFalse(scheduler.is_alive())
        self.assertFalse(stopper.is_alive())
        self.assertTrue(result[0][0])
        self.assertTrue(shutdown_finished.is_set())
        self.assertEqual(len(created_threads), 1)
        self.assertFalse(chaos_engine._crash_workers)
        trigger.assert_not_called()

    def test_failed_docker_termination_is_reported_as_crash_failed(self):
        with (
            patch.object(chaos_engine, "service_is_healthy", return_value=True),
            patch.object(chaos_engine, "run_compose_command", return_value=(False, "mocked")),
            patch.object(chaos_engine, "_chaos_event") as event,
        ):
            success, reason = chaos_engine.trigger_real_failure("api_gateway")

        self.assertFalse(success)
        self.assertEqual(reason, "Docker Compose failure request failed")
        self.assertTrue(
            any(call.args[1] == "crash_failed" for call in event.call_args_list)
        )


class MonitorShutdownListenerTests(unittest.TestCase):
    token = "shutdown-test-token-with-at-least-32-bytes"

    def setUp(self):
        monitor.monitor_stop_event.clear()
        with chaos_engine._crash_state_lock:
            chaos_engine._controller_shutdown_requested.clear()
        self.server = monitor.start_local_shutdown_listener(port=0, token=self.token)
        self.port = self.server.server_address[1]

    def tearDown(self):
        monitor.stop_local_shutdown_listener()
        monitor.monitor_stop_event.clear()
        with chaos_engine._crash_state_lock:
            chaos_engine._controller_shutdown_requested.clear()

    def request(self, method="POST", path="/shutdown", token=None, host=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2)
        headers = {}
        if token is not None:
            headers["X-Internal-Event-Token"] = token
        if host is not None:
            headers["Host"] = host
        try:
            connection.request(method, path, headers=headers)
            response = connection.getresponse()
            response.read()
            return response.status
        finally:
            connection.close()

    def test_listener_is_loopback_only_and_rejects_invalid_requests(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertFalse(
            monitor._shutdown_request_is_authorized(
                "192.0.2.10",
                self.token,
                self.token,
            )
        )
        self.assertEqual(self.request(token=None), 403)
        self.assertEqual(self.request(token="wrong"), 403)
        self.assertEqual(self.request(token=self.token, path="/other"), 404)
        self.assertEqual(self.request(method="GET", token=self.token), 405)
        self.assertFalse(monitor.monitor_stop_event.is_set())

    def test_valid_loopback_shutdown_is_idempotent(self):
        for _ in range(2):
            self.assertEqual(self.request(token=self.token), 202)

        self.assertTrue(monitor.monitor_stop_event.is_set())
        self.assertTrue(chaos_engine._controller_shutdown_requested.is_set())

    def test_shutdown_listener_closes_and_releases_ephemeral_port(self):
        address = self.server.server_address
        monitor.stop_local_shutdown_listener()

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as released:
            released.bind(address)

    def test_listener_drain_refuses_to_wait_on_current_handler(self):
        current_thread = threading.current_thread()
        with self.server._request_threads_condition:
            self.server._request_threads.add(current_thread)
        try:
            with self.assertRaisesRegex(RuntimeError, "request thread"):
                self.server.drain_request_threads()
        finally:
            with self.server._request_threads_condition:
                self.server._request_threads.discard(current_thread)

    def test_listener_shutdown_drains_accepted_handler_after_response(self):
        response_sent = threading.Event()
        release_handler = threading.Event()
        shutdown_finished = threading.Event()
        statuses = []
        real_thread = threading.Thread
        process_request_thread = self.server.process_request_thread

        def hold_handler_after_response(request, client_address):
            process_request_thread(request, client_address)
            response_sent.set()
            if not release_handler.wait(2):
                raise AssertionError("test did not release the completed handler")

        self.server.process_request_thread = hold_handler_after_response
        client = real_thread(
            target=lambda: statuses.append(self.request(token=self.token))
        )
        stopper = None
        address = self.server.server_address
        try:
            client.start()
            self.assertTrue(response_sent.wait(2))
            client.join(2)
            self.assertFalse(client.is_alive())
            self.assertEqual(statuses, [202])

            def stop_listener():
                monitor.stop_local_shutdown_listener()
                shutdown_finished.set()

            stopper = real_thread(target=stop_listener)
            stopper.start()
            self.assertFalse(shutdown_finished.wait(0.05))
            self.assertTrue(self.server._request_threads)

            release_handler.set()
            client.join(2)
            stopper.join(2)

            self.assertFalse(client.is_alive())
            self.assertFalse(stopper.is_alive())
            self.assertTrue(shutdown_finished.is_set())
            self.assertFalse(self.server._request_threads)
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as released:
                released.bind(address)
        finally:
            release_handler.set()
            if client.is_alive():
                client.join(2)
            if stopper is not None and stopper.is_alive():
                stopper.join(2)


class ControllerListenerShutdownTests(unittest.TestCase):
    def test_controller_listener_closes_and_releases_ephemeral_port(self):
        server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            BaseHTTPRequestHandler,
        )
        server.daemon_threads = True
        serving_thread = threading.Thread(target=server.serve_forever, daemon=True)
        serving_thread.start()
        address = server.server_address

        with chaos_engine._controller_lock:
            chaos_engine._controller_server = server
            chaos_engine._controller_server_thread = serving_thread

        try:
            chaos_engine.stop_local_controller()
            self.assertFalse(serving_thread.is_alive())
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as released:
                released.bind(address)
        finally:
            with chaos_engine._crash_state_lock:
                chaos_engine._controller_shutdown_requested.clear()

    def test_controller_listener_drains_an_accepted_request_before_close(self):
        request_entered = threading.Event()
        release_request = threading.Event()
        stop_finished = threading.Event()
        response_status = []
        real_thread = threading.Thread

        class BlockingHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                request_entered.set()
                if not release_request.wait(2):
                    raise AssertionError("test did not release the request")
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, _format, *_args):
                return

        with chaos_engine._controller_work_condition:
            chaos_engine._controller_shutdown_requested.clear()
            chaos_engine._controller_request_threads.clear()
            chaos_engine._crash_workers.clear()
            chaos_engine._active_crash_operations.clear()
            chaos_engine._crashes_in_progress.clear()

        server = chaos_engine._TrackedControllerHTTPServer(
            ("127.0.0.1", 0),
            BlockingHandler,
        )
        server.daemon_threads = True
        serving_thread = real_thread(target=server.serve_forever, daemon=True)
        serving_thread.start()
        address = server.server_address
        with chaos_engine._controller_lock:
            chaos_engine._controller_server = server
            chaos_engine._controller_server_thread = serving_thread

        def send_request():
            connection = http.client.HTTPConnection(
                "127.0.0.1",
                address[1],
                timeout=2,
            )
            try:
                connection.request("GET", "/")
                response = connection.getresponse()
                response.read()
                response_status.append(response.status)
            finally:
                connection.close()

        client_thread = real_thread(target=send_request)
        stopper = None
        try:
            client_thread.start()
            self.assertTrue(request_entered.wait(2))

            def stop_controller():
                chaos_engine.stop_local_controller()
                stop_finished.set()

            stopper = real_thread(target=stop_controller)
            stopper.start()
            self.assertFalse(stop_finished.wait(0.05))
            self.assertGreaterEqual(server.fileno(), 0)

            release_request.set()
            client_thread.join(2)
            stopper.join(2)

            self.assertFalse(client_thread.is_alive())
            self.assertFalse(stopper.is_alive())
            self.assertEqual(response_status, [200])
            self.assertTrue(stop_finished.is_set())
            self.assertFalse(chaos_engine._controller_request_threads)

            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as released:
                released.bind(address)
        finally:
            release_request.set()
            if client_thread.is_alive():
                client_thread.join(2)
            if stopper is not None and stopper.is_alive():
                stopper.join(2)
            with chaos_engine._controller_work_condition:
                chaos_engine._controller_shutdown_requested.clear()


class AutomaticChaosLifecycleTests(unittest.TestCase):
    def test_stop_waits_for_active_automatic_chaos_producer(self):
        stop_event = threading.Event()
        producer_entered = threading.Event()
        release_producer = threading.Event()
        stop_finished = threading.Event()
        real_thread = threading.Thread
        previous_stop = chaos_engine._automatic_chaos_stop
        previous_thread = chaos_engine._automatic_chaos_thread

        def producer():
            producer_entered.set()
            release_producer.wait(2)

        producer_thread = real_thread(target=producer, daemon=False)
        chaos_engine._automatic_chaos_stop = stop_event
        chaos_engine._automatic_chaos_thread = producer_thread
        producer_thread.start()

        def stop():
            chaos_engine.stop_automatic_chaos()
            stop_finished.set()

        stop_thread = real_thread(target=stop)
        stop_thread.start()
        try:
            self.assertTrue(producer_entered.wait(2))
            self.assertTrue(stop_event.wait(2))
            self.assertFalse(stop_finished.wait(0.05))
            release_producer.set()
            stop_thread.join(2)

            self.assertFalse(stop_thread.is_alive())
            self.assertFalse(producer_thread.is_alive())
            self.assertTrue(stop_finished.is_set())
            self.assertIsNone(chaos_engine._automatic_chaos_stop)
            self.assertIsNone(chaos_engine._automatic_chaos_thread)
        finally:
            release_producer.set()
            stop_thread.join(2)
            producer_thread.join(2)
            chaos_engine._automatic_chaos_stop = previous_stop
            chaos_engine._automatic_chaos_thread = previous_thread


class MonitorEntrypointTests(unittest.TestCase):
    def test_monitor_exit_code_is_forwarded_to_python_launcher(self):
        source = Path(monitor.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        entrypoint = next(
            node
            for node in tree.body
            if isinstance(node, ast.If)
            and isinstance(node.test, ast.Compare)
            and isinstance(node.test.left, ast.Name)
            and node.test.left.id == "__name__"
        )
        namespace = {"__name__": "__main__", "main": lambda: 23}

        with self.assertRaises(SystemExit) as raised:
            exec(
                compile(
                    ast.Module(body=[entrypoint], type_ignores=[]),
                    monitor.__file__,
                    "exec",
                ),
                namespace,
            )

        self.assertEqual(raised.exception.code, 23)


class ComposeCommandTests(unittest.TestCase):
    def test_command_forwards_supplied_timeout_to_subprocess(self):
        completed = CompletedProcess([], 0, stdout="", stderr="")
        with patch.object(healer.subprocess, "run", return_value=completed) as run:
            success, _ = healer.run_compose_command(
                "restart",
                "api_gateway",
                timeout=0.75,
            )

        self.assertTrue(success)
        self.assertEqual(run.call_args.kwargs["timeout"], 0.75)

    def test_command_is_pinned_to_project_file_and_allowlisted_service(self):
        completed = CompletedProcess([], 0, stdout="", stderr="")
        with patch.object(healer.subprocess, "run", return_value=completed) as run:
            success, _ = healer.run_compose_command("restart", "api_gateway")

        self.assertTrue(success)
        command = run.call_args[0][0]
        self.assertEqual(command[:4], [
            "docker",
            "compose",
            "--project-name",
            "backend",
        ])
        expected_compose_file = (
            Path(__file__).resolve().parents[1]
            / "backend"
            / "docker-compose.yml"
        )
        self.assertEqual(command[4:6], ["-f", str(expected_compose_file)])
        self.assertEqual(command[-2:], ["restart", "api_gateway"])
        self.assertEqual(run.call_args.kwargs["cwd"], str(healer.PROJECT_ROOT))
        self.assertEqual(
            run.call_args.kwargs["env"]["COMPOSE_PROJECT_NAME"],
            "backend",
        )

    def test_compose_file_declares_backend_project_name(self):
        with open(healer.COMPOSE_FILE, encoding="utf-8") as compose_file:
            first_line = compose_file.readline().strip()

        self.assertEqual(first_line, "name: backend")

    def test_unknown_service_never_invokes_compose(self):
        with patch.object(healer.subprocess, "run") as run:
            success, _ = healer.run_compose_command("restart", "other_project_service")

        self.assertFalse(success)
        run.assert_not_called()


class MonitorLoopIsolationTests(unittest.TestCase):
    def setUp(self):
        monitor.monitor_stop_event.clear()
        event_writer_shutdown = patch.object(
            monitor,
            "shutdown_healing_event_writer",
            return_value={
                "completed": True,
                "pending_records": 0,
                "failed_records": 0,
            },
        )
        event_writer_shutdown.start()
        self.addCleanup(event_writer_shutdown.stop)
        self.previous_state = {
            "service_status": monitor.service_status.copy(),
            "last_health_logged": monitor.last_health_logged.copy(),
            "active_failures": monitor.active_failures.copy(),
            "outage_started_at": monitor.outage_started_at.copy(),
            "outage_detected_at": monitor.outage_detected_at.copy(),
            "recovery_in_progress": monitor.recovery_in_progress.copy(),
            "recovery_workers": monitor.recovery_workers.copy(),
            "last_recovered_at": monitor.last_recovered_at.copy(),
        }
        with monitor.recovery_state_lock:
            monitor.service_status.update({
                name: "unknown" for name in monitor.SERVICES
            })
            monitor.last_health_logged.update({
                name: 0 for name in monitor.SERVICES
            })
            monitor.active_failures.clear()
            monitor.outage_started_at.clear()
            monitor.outage_detected_at.clear()
            monitor.recovery_in_progress.clear()
            monitor.recovery_workers.clear()
            monitor.last_recovered_at.update({
                name: 0.0 for name in monitor.SERVICES
            })

    def tearDown(self):
        with monitor.recovery_state_lock:
            for name, values in self.previous_state.items():
                target = getattr(monitor, name)
                target.clear()
                target.update(values)

    def _run_monitor_with_exit(
        self,
        exit_code,
        writer_completed,
        event_writer_completed=True,
    ):
        with (
            patch.object(monitor, "log_event", side_effect=SystemExit(exit_code)),
            patch.object(monitor, "request_monitor_stop"),
            patch.object(monitor, "request_controller_shutdown"),
            patch.object(monitor, "stop_automatic_chaos"),
            patch.object(monitor, "stop_local_controller"),
            patch.object(monitor, "stop_local_shutdown_listener"),
            patch.object(monitor, "_drain_recovery_workers", return_value=True),
            patch.object(
                monitor,
                "shutdown_healing_event_writer",
                return_value={
                    "completed": event_writer_completed,
                    "pending_records": 0 if event_writer_completed else 1,
                    "failed_records": 0,
                },
            ),
            patch.object(
                monitor,
                "shutdown_health_check_writer",
                return_value={
                    "completed": writer_completed,
                    "pending_records": 0 if writer_completed else 1,
                    "failed_records": 0,
                },
            ),
            patch("builtins.print"),
        ):
            monitor.monitor_loop(stop_event=Mock())

    def test_cleanup_failure_overrides_successful_system_exit(self):
        with self.assertRaises(RuntimeError) as raised:
            self._run_monitor_with_exit(0, writer_completed=False)

        self.assertIn("health-check writer did not complete", str(raised.exception))
        self.assertIsInstance(raised.exception.__cause__, SystemExit)
        self.assertEqual(raised.exception.__cause__.code, 0)

    def test_healing_event_writer_failure_overrides_successful_exit(self):
        with self.assertRaises(RuntimeError) as raised:
            self._run_monitor_with_exit(
                0,
                writer_completed=True,
                event_writer_completed=False,
            )

        self.assertIn("healing-event writer did not complete", str(raised.exception))
        self.assertIsInstance(raised.exception.__cause__, SystemExit)
        self.assertEqual(raised.exception.__cause__.code, 0)

    def test_successful_cleanup_preserves_zero_system_exit(self):
        with self.assertRaises(SystemExit) as raised:
            self._run_monitor_with_exit(0, writer_completed=True)

        self.assertEqual(raised.exception.code, 0)

    def test_cleanup_failure_preserves_nonzero_system_exit(self):
        with self.assertRaises(SystemExit) as raised:
            self._run_monitor_with_exit(7, writer_completed=False)

        self.assertEqual(raised.exception.code, 7)

    def test_service_exception_does_not_skip_other_services(self):
        failed_service = sorted(monitor.SERVICES)[0]
        checked = []

        def check(name):
            checked.append(name)
            if name == failed_service:
                raise RuntimeError("mocked health processing failure")
            return "healthy", 1.25

        with (
            patch.object(monitor, "check_service_health", side_effect=check),
            patch.object(monitor, "log_event") as log_event,
            patch.object(monitor, "_persist_health_sample"),
            patch.object(monitor, "_wait_for_recovery_workers", return_value=(True, 0)),
            patch.object(monitor, "shutdown_health_check_writer", return_value={
                "completed": True,
                "pending_records": 0,
            }),
            patch.object(
                monitor,
                "monitor_stop_event",
                Mock(is_set=Mock(return_value=False), wait=Mock(side_effect=StopIteration)),
            ),
        ):
            with self.assertRaises(StopIteration):
                monitor.monitor_loop()

        self.assertEqual(checked, sorted(monitor.SERVICES))
        self.assertTrue(
            any(
                call.kwargs.get("service_name") == failed_service
                and failed_service in call.args[0]
                and "RuntimeError" in call.args[0]
                for call in log_event.call_args_list
                if call.args
            )
        )

    def test_healthy_and_unhealthy_status_transitions_are_preserved(self):
        service = "auth_service"

        with (
            patch.object(
                monitor,
                "check_service_health",
                return_value=("healthy", 1.5),
            ),
            patch.object(monitor, "log_event"),
            patch.object(monitor, "_persist_health_sample"),
            patch.object(monitor, "_schedule_recovery") as schedule,
        ):
            monitor._process_service_health(service)

        self.assertEqual(monitor.service_status[service], "healthy")
        self.assertNotIn(service, monitor.active_failures)
        schedule.assert_not_called()

        with (
            patch.object(
                monitor,
                "check_service_health",
                return_value=("unhealthy", None),
            ),
            patch.object(monitor, "log_event") as log_event,
            patch.object(monitor, "_persist_health_sample"),
            patch.object(monitor, "_schedule_recovery") as schedule,
        ):
            monitor._process_service_health(service)

        self.assertEqual(monitor.service_status[service], "unhealthy")
        self.assertIn(service, monitor.active_failures)
        self.assertIn(service, monitor.outage_started_at)
        schedule.assert_called_once_with(service)
        self.assertTrue(
            any(
                call.kwargs.get("event_type") == "failure_detected"
                for call in log_event.call_args_list
            )
        )

    def test_health_write_failure_does_not_skip_unhealthy_recovery_scheduling(self):
        service = "auth_service"
        with (
            patch.object(
                monitor,
                "check_service_health",
                return_value=("unhealthy", None),
            ),
            patch.object(monitor, "log_event"),
            patch.object(
                monitor,
                "log_health_check",
                side_effect=RuntimeError("mocked persistence failure"),
            ),
            patch("builtins.print"),
            patch.object(monitor, "_schedule_recovery") as schedule,
        ):
            monitor._process_service_health(service)

        self.assertIn(service, monitor.active_failures)
        schedule.assert_called_once_with(service)

    def test_each_sample_is_persisted_once_with_utc_observation_time(self):
        service = "auth_service"
        with (
            patch.object(
                monitor,
                "check_service_health",
                return_value=("healthy", 1.5),
            ),
            patch.object(monitor, "log_event"),
            patch.object(monitor, "_persist_health_sample") as persist,
        ):
            monitor._process_service_health(service)

        persist.assert_called_once()
        self.assertEqual(persist.call_args.args[:3], (service, "healthy", 1.5))
        observed_at = persist.call_args.args[3]
        self.assertIsNotNone(observed_at.tzinfo)
        self.assertEqual(observed_at.utcoffset().total_seconds(), 0)

    def test_requested_stop_drains_health_writer(self):
        stopped_event = Mock(is_set=Mock(return_value=True))
        shutdown_order = []

        def wait_for_drain(_timeout):
            shutdown_order.append("workers")
            return (False, 1) if shutdown_order.count("workers") == 1 else (True, 0)

        with (
            patch.object(monitor, "log_event"),
            patch.object(
                monitor,
                "_wait_for_recovery_workers",
                side_effect=wait_for_drain,
            ) as wait_for_workers_mock,
            patch.object(
                monitor,
                "shutdown_healing_event_writer",
                side_effect=lambda *_args: shutdown_order.append("events") or {
                    "completed": True,
                    "pending_records": 0,
                    "failed_records": 0,
                },
            ) as shutdown_events,
            patch.object(
                monitor,
                "shutdown_health_check_writer",
                side_effect=lambda *_args: shutdown_order.append("writer") or {
                    "completed": True,
                    "pending_records": 0,
                },
            ) as shutdown_writer,
            patch("builtins.print"),
        ):
            monitor.monitor_loop(stop_event=stopped_event)

        self.assertEqual(wait_for_workers_mock.call_count, 2)
        self.assertEqual(
            shutdown_order,
            ["workers", "workers", "events", "writer"],
        )
        shutdown_events.assert_called_once_with(
            monitor.HEALING_EVENT_WRITER_SHUTDOWN_TIMEOUT_SECONDS
        )
        shutdown_writer.assert_called_once_with(
            monitor.HEALTH_WRITER_SHUTDOWN_TIMEOUT_SECONDS
        )

    def test_health_writer_stays_open_until_recovery_workers_finish(self):
        recovery_started = threading.Event()
        release_recovery = threading.Event()
        recovery_finished = threading.Event()
        writer_stopped = threading.Event()
        order = []
        real_thread = threading.Thread

        def recovery_worker():
            recovery_started.set()
            try:
                release_recovery.wait(2)
            finally:
                order.append("worker")
                with monitor.recovery_state_lock:
                    monitor.recovery_workers.discard(threading.current_thread())
                recovery_finished.set()

        worker = real_thread(target=recovery_worker, daemon=True)
        with monitor.recovery_state_lock:
            monitor.recovery_workers.add(worker)
        worker.start()

        def stop_writer(*_args):
            order.append("writer")
            writer_stopped.set()
            return {"completed": True, "pending_records": 0}

        with (
            patch.object(monitor, "log_event"),
            patch.object(monitor, "stop_automatic_chaos"),
            patch.object(monitor, "stop_local_controller"),
            patch.object(monitor, "stop_local_shutdown_listener"),
            patch.object(
                monitor,
                "shutdown_healing_event_writer",
                side_effect=lambda *_args: order.append("events") or {
                    "completed": True,
                    "pending_records": 0,
                },
            ),
            patch.object(monitor, "shutdown_health_check_writer", side_effect=stop_writer),
        ):
            loop_thread = real_thread(
                target=lambda: monitor.monitor_loop(
                    stop_event=Mock(is_set=Mock(return_value=True))
                )
            )
            loop_thread.start()
            try:
                self.assertTrue(recovery_started.wait(2))
                self.assertFalse(writer_stopped.wait(0.05))
            finally:
                release_recovery.set()
                loop_thread.join(2)
                worker.join(2)

        self.assertTrue(recovery_finished.is_set())
        self.assertTrue(writer_stopped.is_set())
        self.assertFalse(loop_thread.is_alive())
        self.assertEqual(order, ["worker", "events", "writer"])

    def test_repeated_interruptions_during_drain_defer_writer_shutdown(self):
        order = []
        worker_calls = 0

        def stop_listener():
            order.append("listener")
            if order.count("listener") == 1:
                raise KeyboardInterrupt

        def drain_workers():
            nonlocal worker_calls
            worker_calls += 1
            order.append("workers")
            if worker_calls < 3:
                raise KeyboardInterrupt
            return True

        with (
            patch.object(monitor, "log_event"),
            patch.object(monitor, "stop_automatic_chaos"),
            patch.object(monitor, "stop_local_controller"),
            patch.object(
                monitor,
                "stop_local_shutdown_listener",
                side_effect=stop_listener,
            ),
            patch.object(monitor, "_drain_recovery_workers", side_effect=drain_workers),
            patch.object(
                monitor,
                "shutdown_healing_event_writer",
                side_effect=lambda *_args: order.append("events") or {
                    "completed": True,
                    "pending_records": 0,
                },
            ),
            patch.object(
                monitor,
                "shutdown_health_check_writer",
                side_effect=lambda *_args: order.append("writer") or {
                    "completed": True,
                    "pending_records": 0,
                },
            ),
            patch("builtins.print"),
        ):
            with self.assertRaises(KeyboardInterrupt):
                monitor.monitor_loop(
                    stop_event=Mock(is_set=Mock(return_value=True))
                )

        self.assertEqual(
            order,
            [
                "listener",
                "listener",
                "workers",
                "workers",
                "workers",
                "events",
                "writer",
            ],
        )

    def test_startup_logging_failure_still_shuts_down_health_writer(self):
        with (
            patch.object(
                monitor,
                "log_event",
                side_effect=RuntimeError("mocked startup logging failure"),
            ),
            patch.object(
                monitor,
                "_wait_for_recovery_workers",
                return_value=(True, 0),
            ),
            patch.object(
                monitor,
                "shutdown_health_check_writer",
                return_value={
                    "completed": True,
                    "pending_records": 0,
                    "failed_records": 0,
                },
            ) as shutdown_writer,
        ):
            with self.assertRaises(RuntimeError):
                monitor.monitor_loop(stop_event=Mock(is_set=Mock(return_value=False)))

        shutdown_writer.assert_called_once_with(
            monitor.HEALTH_WRITER_SHUTDOWN_TIMEOUT_SECONDS
        )

    def test_outer_handler_continues_after_cycle_level_exception(self):
        class FlakyServiceSet(set):
            fail_first_iteration = True

            def __iter__(self):
                if self.fail_first_iteration:
                    self.fail_first_iteration = False
                    raise RuntimeError("mocked cycle-level failure")
                return super().__iter__()

        checked = []
        original_services = monitor.SERVICES
        monitor.SERVICES = FlakyServiceSet(original_services)

        try:
            with (
                patch.object(
                    monitor,
                    "check_service_health",
                    side_effect=lambda name: (
                        checked.append(name) or ("healthy", 1.0)
                    ),
                ),
                patch.object(monitor, "log_event") as log_event,
                patch.object(monitor, "_persist_health_sample"),
                patch.object(monitor, "_wait_for_recovery_workers", return_value=(True, 0)),
                patch.object(monitor, "shutdown_health_check_writer", return_value={
                    "completed": True,
                    "pending_records": 0,
                }),
                patch.object(
                    monitor,
                    "monitor_stop_event",
                    Mock(
                        is_set=Mock(return_value=False),
                        wait=Mock(side_effect=[False, StopIteration]),
                    ),
                ),
            ):
                with self.assertRaises(StopIteration):
                    monitor.monitor_loop()
        finally:
            monitor.SERVICES = original_services

        self.assertEqual(sorted(checked), sorted(original_services))
        self.assertTrue(
            any(
                call.args and "Monitor error: RuntimeError." in call.args[0]
                for call in log_event.call_args_list
            )
        )


class RecoveryWorkerTests(unittest.TestCase):
    service = "auth_service"

    def setUp(self):
        monitor.monitor_stop_event.clear()
        with chaos_engine._crash_state_lock:
            chaos_engine._controller_shutdown_requested.clear()
        with monitor.recovery_state_lock:
            monitor.active_failures.clear()
            monitor.outage_started_at.clear()
            monitor.outage_detected_at.clear()
            monitor.recovery_in_progress.clear()
            monitor.recovery_workers.clear()
            monitor.last_healed[self.service] = 0
            monitor.last_recovered_at[self.service] = 0

    def tearDown(self):
        with monitor.recovery_state_lock:
            monitor.active_failures.clear()
            monitor.outage_started_at.clear()
            monitor.outage_detected_at.clear()
            monitor.recovery_in_progress.clear()
            monitor.recovery_workers.clear()

    def test_shutdown_blocks_new_recovery_scheduling(self):
        monitor.active_failures.add(self.service)
        monitor.outage_started_at[self.service] = 1.0
        monitor.request_monitor_stop()

        with patch.object(monitor, "select_strategy") as select_strategy:
            self.assertFalse(monitor._schedule_recovery(self.service))

        select_strategy.assert_not_called()
        self.assertNotIn(self.service, monitor.recovery_in_progress)

    def test_controller_shutdown_intent_blocks_recovery_worker_registration(self):
        selected = threading.Event()
        continue_selection = threading.Event()
        created_workers = []

        class FakeWorker:
            def __init__(self, *args, **kwargs):
                self.started = False
                created_workers.append(self)

            def start(self):
                self.started = True

        def select_strategy():
            selected.set()
            if not continue_selection.wait(2):
                raise AssertionError("test did not release strategy selection")
            return "RESTART"

        monitor.active_failures.add(self.service)
        monitor.outage_started_at[self.service] = 1.0
        real_thread_class = threading.Thread
        outcome = []
        with (
            patch.object(monitor, "select_strategy", side_effect=select_strategy),
            patch.object(monitor, "log_event"),
            patch.object(monitor.threading, "Thread", FakeWorker),
        ):
            scheduling_thread = real_thread_class(
                target=lambda: outcome.append(monitor._schedule_recovery(self.service))
            )
            scheduling_thread.start()
            self.assertTrue(selected.wait(2))
            chaos_engine.request_controller_shutdown()
            continue_selection.set()
            scheduling_thread.join(2)

        self.assertFalse(scheduling_thread.is_alive())
        self.assertEqual(outcome, [False])
        self.assertEqual(len(created_workers), 1)
        self.assertFalse(created_workers[0].started)
        self.assertNotIn(self.service, monitor.recovery_in_progress)

    def test_shutdown_racing_strategy_selection_prevents_worker_start(self):
        selected = threading.Event()
        continue_selection = threading.Event()
        created_workers = []

        class FakeWorker:
            def __init__(self, *args, **kwargs):
                self.started = False
                created_workers.append(self)

            def start(self):
                self.started = True

        def select_strategy():
            selected.set()
            if not continue_selection.wait(2):
                raise AssertionError("test did not release strategy selection")
            return "RESTART"

        monitor.active_failures.add(self.service)
        monitor.outage_started_at[self.service] = 1.0
        real_thread_class = threading.Thread
        outcome = []

        with (
            patch.object(monitor, "select_strategy", side_effect=select_strategy),
            patch.object(monitor, "log_event"),
            patch.object(monitor.threading, "Thread", FakeWorker),
        ):
            scheduling_thread = real_thread_class(
                target=lambda: outcome.append(monitor._schedule_recovery(self.service))
            )
            scheduling_thread.start()
            self.assertTrue(selected.wait(2))
            monitor.request_monitor_stop()
            continue_selection.set()
            scheduling_thread.join(2)

        self.assertFalse(scheduling_thread.is_alive())
        self.assertEqual(outcome, [False])
        self.assertEqual(len(created_workers), 1)
        self.assertFalse(created_workers[0].started)
        self.assertNotIn(self.service, monitor.recovery_in_progress)

    def test_total_recovery_time_uses_original_outage_timestamp(self):
        outage_start = 1000.0
        monitor.active_failures.add(self.service)
        monitor.outage_started_at[self.service] = outage_start
        monitor.outage_detected_at[self.service] = "outage-start"
        monitor.recovery_in_progress.add(self.service)

        with (
            patch.object(monitor, "heal_service", return_value=(True, 1.0)) as heal,
            patch.object(monitor, "check_service_health", return_value=("healthy", 2.5)),
            patch.object(monitor, "update_score") as update_score,
            patch.object(monitor, "log_event") as log_event,
            patch.object(monitor, "_persist_health_sample"),
            patch.object(
                monitor.time,
                "perf_counter",
                side_effect=[1010.0, 1011.0, 1012.4, 1012.4],
            ),
            patch.object(monitor.time, "monotonic", return_value=500.0),
        ):
            monitor._recovery_worker(self.service, "RESTART", outage_start)

        heal.assert_called_once_with(
            self.service,
            strategy="RESTART",
            outage_started_at=outage_start,
        )
        update_score.assert_called_once_with(
            "RESTART",
            12.4,
            True,
            service_name=self.service,
        )
        self.assertNotIn(self.service, monitor.active_failures)

        success_event = next(
            call for call in log_event.call_args_list
            if call.kwargs.get("event_type") == "heal_success"
        )
        self.assertEqual(success_event.kwargs["recovery_time_seconds"], 12.4)
        self.assertEqual(success_event.kwargs["healing_duration_seconds"], 1.0)

    def test_failed_attempt_updates_bandit_false_and_keeps_outage_timer(self):
        outage_start = 2000.0
        monitor.active_failures.add(self.service)
        monitor.outage_started_at[self.service] = outage_start
        monitor.outage_detected_at[self.service] = "outage-start"
        monitor.recovery_in_progress.add(self.service)

        with (
            patch.object(monitor, "heal_service", return_value=(False, 5.0)),
            patch.object(monitor, "check_service_health", return_value=("unhealthy", None)),
            patch.object(monitor, "update_score") as update_score,
            patch.object(monitor, "log_event") as log_event,
            patch.object(monitor, "_persist_health_sample"),
            patch.object(monitor.time, "perf_counter", return_value=2005.0),
            patch.object(monitor.time, "monotonic", return_value=500.0),
        ):
            monitor._recovery_worker(self.service, "RECREATE", outage_start)

        update_score.assert_called_once_with(
            "RECREATE",
            5.0,
            False,
            service_name=self.service,
        )
        self.assertIn(self.service, monitor.active_failures)
        self.assertEqual(monitor.outage_started_at[self.service], outage_start)
        failed_event = next(
            call for call in log_event.call_args_list
            if call.kwargs.get("event_type") == "heal_failed"
        )
        self.assertEqual(failed_event.kwargs["recovery_time_seconds"], 5.0)
        self.assertEqual(failed_event.kwargs["healing_duration_seconds"], 0.0)

    def test_only_one_worker_is_scheduled_for_a_service(self):
        monitor.active_failures.add(self.service)
        monitor.outage_started_at[self.service] = 1000.0
        created_threads = []
        results = []
        barrier = threading.Barrier(2)
        real_thread = threading.Thread

        class FakeThread:
            def __init__(self, *args, **kwargs):
                created_threads.append(self)

            def start(self):
                return None

        def schedule():
            barrier.wait()
            results.append(monitor._schedule_recovery(self.service))

        with (
            patch.object(monitor, "select_strategy", return_value="RESTART"),
            patch.object(monitor, "log_event"),
            patch.object(monitor.threading, "Thread", FakeThread),
        ):
            callers = [real_thread(target=schedule) for _ in range(2)]
            for caller in callers:
                caller.start()
            for caller in callers:
                caller.join()

        self.assertEqual(len(created_threads), 1)
        self.assertEqual(sorted(results), [False, True])
        self.assertIn(self.service, monitor.recovery_in_progress)

    def test_worker_starts_when_selection_persistence_fails(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            score_path = Path(temp_dir) / "scores.json"
            monitor.active_failures.add(self.service)
            monitor.outage_started_at[self.service] = 1000.0
            created_threads = []

            class FakeThread:
                def __init__(self, target, args, **_kwargs):
                    self.target = target
                    self.args = args
                    self.started = False
                    created_threads.append(self)

                def start(self):
                    self.started = True

            def select_with_failed_persistence():
                with patch.object(bandit, "log_bandit_events", return_value=False):
                    return bandit.select_strategy()

            with (
                patch.object(bandit, "SCORES_FILE", str(score_path)),
                patch.object(bandit.random, "random", return_value=0.99),
                patch.object(bandit, "_print_status"),
                patch.object(
                    monitor,
                    "select_strategy",
                    side_effect=select_with_failed_persistence,
                ),
                patch.object(monitor, "log_event"),
                patch.object(monitor.threading, "Thread", FakeThread),
            ):
                scheduled = monitor._schedule_recovery(self.service)

            self.assertTrue(scheduled)
            self.assertEqual(len(created_threads), 1)
            self.assertTrue(created_threads[0].started)
            self.assertIs(created_threads[0].target, monitor._recovery_worker)
            self.assertIn(self.service, monitor.recovery_in_progress)

    def test_recovery_cooldown_prevents_another_attempt(self):
        monitor.active_failures.add(self.service)
        monitor.outage_started_at[self.service] = 1000.0
        monitor.last_healed[self.service] = 100.0 - monitor.HEAL_COOLDOWN + 1.0

        with (
            patch.object(monitor.time, "monotonic", return_value=100.0),
            patch.object(monitor, "select_strategy") as select_strategy,
        ):
            self.assertFalse(monitor._schedule_recovery(self.service))

        select_strategy.assert_not_called()
        self.assertNotIn(self.service, monitor.recovery_in_progress)

    def test_worker_cleanup_runs_after_unexpected_recovery_error(self):
        monitor.recovery_in_progress.add(self.service)

        with (
            patch.object(monitor, "_run_recovery", side_effect=RuntimeError("test")),
            patch.object(monitor, "log_event"),
            patch.object(monitor.time, "monotonic", return_value=123.0),
        ):
            monitor._recovery_worker(self.service, "RESTART", 1000.0)

        self.assertNotIn(self.service, monitor.recovery_in_progress)
        self.assertEqual(monitor.last_healed[self.service], 123.0)

    def test_monitor_checks_other_services_while_recovery_workers_are_pending(self):
        created_threads = []

        class FakeThread:
            def __init__(self, *args, **kwargs):
                created_threads.append(self)

            def start(self):
                return None

        with (
            patch.object(monitor, "check_service_health", return_value=("unhealthy", None)) as check,
            patch.object(monitor, "select_strategy", return_value="RESTART"),
            patch.object(monitor, "log_event"),
            patch.object(monitor, "_persist_health_sample"),
            patch.object(monitor.threading, "Thread", FakeThread),
            patch.object(
                monitor,
                "_wait_for_recovery_workers",
                side_effect=[(False, 4), (True, 0)],
            ),
            patch.object(
                monitor,
                "shutdown_healing_event_writer",
                return_value={
                    "completed": True,
                    "pending_records": 0,
                    "failed_records": 0,
                },
            ),
            patch.object(monitor, "shutdown_health_check_writer", return_value={
                "completed": True,
                "pending_records": 0,
            }),
            patch.object(
                monitor,
                "monitor_stop_event",
                Mock(is_set=Mock(return_value=False), wait=Mock(return_value=True)),
            ),
        ):
            monitor.monitor_loop()

        self.assertEqual(check.call_count, len(monitor.SERVICES))
        self.assertEqual(len(created_threads), len(monitor.SERVICES))
        self.assertEqual(monitor.recovery_in_progress, set(monitor.SERVICES))


if __name__ == "__main__":
    unittest.main()
