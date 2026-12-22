import math
import os
import subprocess
import time
from pathlib import Path

import requests

from database.events_db import log_event


PROJECT_ROOT = Path(__file__).resolve().parents[1]
COMPOSE_FILE = PROJECT_ROOT / "backend" / "docker-compose.yml"
COMPOSE_PROJECT_NAME = "backend"

SERVICE_HEALTH_URLS = {
    "api_gateway": "http://localhost:8000/health",
    "auth_service": "http://localhost:8001/health",
    "user_service": "http://localhost:8002/health",
    "data_service": "http://localhost:8003/health",
}

SERVICE_NAMES = set(SERVICE_HEALTH_URLS)
STRATEGIES = {"RESTART", "STOP_START", "RECREATE"}
DEFAULT_RECOVERY_TIMEOUT_SECONDS = 60.0
MIN_RECOVERY_TIMEOUT_SECONDS = 0.01
MAX_RECOVERY_TIMEOUT_SECONDS = 300.0
HEALTH_PROBE_TIMEOUT_SECONDS = 2.0
HEALTH_POLL_INTERVAL_SECONDS = 1.0
MIN_HEALTH_POLL_BUDGET_SECONDS = 0.001


def validate_recovery_timeout(value):
    """Require a finite recovery timeout in [0.01, 300] seconds."""
    if value is None:
        return DEFAULT_RECOVERY_TIMEOUT_SECONDS

    try:
        timeout = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(
            "RECOVERY_TIMEOUT_SECONDS must be a finite number from 0.01 "
            "through 300 seconds"
        ) from None

    if (
        not math.isfinite(timeout)
        or timeout < MIN_RECOVERY_TIMEOUT_SECONDS
        or timeout > MAX_RECOVERY_TIMEOUT_SECONDS
    ):
        raise ValueError(
            "RECOVERY_TIMEOUT_SECONDS must be a finite number from 0.01 "
            "through 300 seconds"
        )

    return timeout


def health_response_is_healthy(response, service_name):
    if service_name not in SERVICE_NAMES:
        return False

    try:
        if not 200 <= response.status_code < 300:
            return False
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError):
        return False

    return (
        isinstance(payload, dict)
        and payload.get("status") == "healthy"
        and payload.get("service") == service_name
    )


def log_line(message):
    print(f"[HEALER] {message}", flush=True)


def run_compose_command(action, service_name, timeout=60):
    if service_name not in SERVICE_NAMES:
        return False, "Unknown Compose service"

    operations = {
        "kill": ["kill", "--signal", "SIGKILL", service_name],
        "restart": ["restart", service_name],
        "stop": ["stop", service_name],
        "start": ["start", service_name],
        "recreate": ["up", "-d", "--no-deps", "--force-recreate", service_name],
    }
    operation = operations.get(action)
    if operation is None:
        return False, "Unknown Compose operation"

    command = [
        "docker",
        "compose",
        "--project-name",
        COMPOSE_PROJECT_NAME,
        "-f",
        str(COMPOSE_FILE),
        *operation,
    ]
    command_env = os.environ.copy()
    command_env["COMPOSE_PROJECT_NAME"] = COMPOSE_PROJECT_NAME
    try:
        result = subprocess.run(
            command,
            cwd=str(PROJECT_ROOT),
            env=command_env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"Docker Compose command failed: {type(exc).__name__}"

    if result.returncode != 0:
        return False, "Docker Compose returned a non-zero status"
    return True, ""


def service_is_healthy(name, timeout=HEALTH_PROBE_TIMEOUT_SECONDS):
    url = SERVICE_HEALTH_URLS.get(name)
    if not url:
        return False

    try:
        response = requests.get(url, timeout=timeout)
    except requests.RequestException:
        return False

    return health_response_is_healthy(response, name)


def _log_deadline_expired(name, stage):
    log_line(f"Recovery deadline expired for {name} during {stage}")


def _wait_for_healthy(name, deadline):
    """Poll within a monotonic budget; Requests timeouts are not total-call deadlines."""

    while True:
        remaining = deadline - time.monotonic()
        if remaining <= MIN_HEALTH_POLL_BUDGET_SECONDS:
            if remaining <= 0:
                _log_deadline_expired(name, "health polling")
            return False

        healthy = service_is_healthy(
            name,
            timeout=min(HEALTH_PROBE_TIMEOUT_SECONDS, remaining),
        )
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            _log_deadline_expired(name, "health polling")
            return False
        if healthy:
            return True

        if remaining <= MIN_HEALTH_POLL_BUDGET_SECONDS:
            return False
        time.sleep(min(HEALTH_POLL_INTERVAL_SECONDS, remaining))


def heal_service(name, event_id=None, strategy="RESTART", outage_started_at=None):
    if name not in SERVICE_NAMES:
        log_line(f"Unknown Compose service: {name}")
        return False, 0

    if strategy not in STRATEGIES:
        log_line(f"Unknown recovery strategy: {strategy}")
        return False, 0

    try:
        recovery_timeout = validate_recovery_timeout(
            os.getenv("RECOVERY_TIMEOUT_SECONDS")
        )
    except ValueError as exc:
        log_line(f"Invalid recovery timeout configuration: {exc}")
        return False, 0

    deadline = time.monotonic() + recovery_timeout
    started_at = (
        outage_started_at
        if outage_started_at is not None
        else time.perf_counter()
    )
    log_event(
        name,
        "heal_attempt",
        strategy=strategy,
        detail=f"Docker Compose {strategy} recovery attempt started",
    )
    log_line(f"Applying {strategy} to Compose service {name}")

    if strategy == "RESTART":
        operations = ["restart"]
    elif strategy == "STOP_START":
        operations = ["stop", "start"]
    else:
        operations = ["recreate"]

    for operation in operations:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            _log_deadline_expired(name, f"before Compose {operation}")
            recovery_time = round(time.perf_counter() - started_at, 2)
            return False, recovery_time

        success, _ = run_compose_command(
            operation,
            name,
            timeout=min(60.0, remaining),
        )
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            _log_deadline_expired(name, f"during Compose {operation}")
            recovery_time = round(time.perf_counter() - started_at, 2)
            return False, recovery_time
        if not success:
            recovery_time = round(time.perf_counter() - started_at, 2)
            log_line(f"{strategy} failed for {name}")
            return False, recovery_time

    if not _wait_for_healthy(name, deadline):
        recovery_time = round(time.perf_counter() - started_at, 2)
        log_line(f"{name} did not become healthy after {strategy}")
        return False, recovery_time

    recovery_time = round(time.perf_counter() - started_at, 2)
    log_line(f"{name} recovered with {strategy} in {recovery_time}s")
    return True, recovery_time
