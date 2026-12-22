import requests
import time
import os
import sys
import subprocess
from datetime import datetime

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from database.events_db import log_event

LOG_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    '..', 'logs', 'events.log'
)

SERVICE_URLS = {
    "auth_service": "https://auth-service.ambitiousbush-cb3ead78.centralindia.azurecontainerapps.io",
    "user_service": "https://user-service.ambitiousbush-cb3ead78.centralindia.azurecontainerapps.io",
    "data_service": "https://data-service.ambitiousbush-cb3ead78.centralindia.azurecontainerapps.io",
    "api_gateway":  "https://api-gateway.ambitiousbush-cb3ead78.centralindia.azurecontainerapps.io",
}

AZURE_RESOURCE_GROUP = os.getenv("AZURE_RESOURCE_GROUP", "naaci-market")
AZ_CLI = "az.cmd" if os.name == "nt" else "az"
AZURE_APP_NAMES = {name: name.replace("_", "-") for name in SERVICE_URLS}


def log_line(message):
    timestamp = datetime.now().strftime("%H:%M:%S")
    formatted = f"[HEALER] [{timestamp}] {message}"
    print(formatted)
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    with open(LOG_FILE, 'a') as f:
        f.write(formatted + '\n')


def _run_az(args, retries=1):
    last_error = None
    for attempt in range(retries + 1):
        try:
            return subprocess.run(
                [AZ_CLI] + args,
                check=True,
                capture_output=True,
                text=True,
            )
        
        except subprocess.CalledProcessError as e:
            last_error = e
            log_line(
                f"Azure CLI failed (exit code {e.returncode}). "
                f"Command: {' '.join(e.cmd)}. "
                f"Error: {(e.stderr or e.stdout or str(e)).strip()}"
            )
            if attempt < retries:
                time.sleep(2)
    raise last_error

def _get_latest_revision(azure_name):
    return _run_az([
        "containerapp", "show",
        "--name", azure_name,
        "--resource-group", AZURE_RESOURCE_GROUP,
        "--query", "properties.latestRevisionName",
        "--output", "tsv",
    ]).stdout.strip()


def _do_restart(azure_name, revision):
    _run_az([
        "containerapp", "revision", "restart",
        "--name", azure_name,
        "--resource-group", AZURE_RESOURCE_GROUP,
        "--revision", revision,
        "--only-show-errors",
    ])
    return revision


def _do_stop_start(azure_name, revision):
    _run_az([
        "containerapp", "revision", "deactivate",
        "--name", azure_name,
        "--resource-group", AZURE_RESOURCE_GROUP,
        "--revision", revision,
        "--only-show-errors",
    ])
    time.sleep(0.5)
    _run_az([
        "containerapp", "revision", "activate",
        "--name", azure_name,
        "--resource-group", AZURE_RESOURCE_GROUP,
        "--revision", revision,
        "--only-show-errors",
    ])
    return revision


def _do_recreate(azure_name, revision):
    new_suffix = f"realcrash{int(time.time())}"
    _run_az([
        "containerapp", "update",
        "--name", azure_name,
        "--resource-group", AZURE_RESOURCE_GROUP,
        "--revision-suffix", new_suffix,
        "--set-env-vars", f"HEAL_TRIGGER={new_suffix}",
        "--only-show-errors",
    ])
    return f"{azure_name}--{new_suffix}"


STRATEGY_HANDLERS = {
    "RESTART": _do_restart,
    "STOP_START": _do_stop_start,
    "RECREATE": _do_recreate,
}


def heal_service(name, event_id=None, strategy="RESTART"):
    url = SERVICE_URLS.get(name)
    azure_name = AZURE_APP_NAMES.get(name)
    if not url:
        log_line(f"Unknown service: {name}")
        return False, 0

    handler = STRATEGY_HANDLERS.get(strategy)
    if handler is None:
        log_line(f"Unknown strategy '{strategy}' — falling back to RESTART")
        handler = _do_restart

    log_line(f"Attempting to heal {name} using strategy: {strategy}")
    log_event(name, "heal_attempt", strategy=strategy)
    start = time.time()

    try:
        revision = _get_latest_revision(azure_name)
        applied_revision = handler(azure_name, revision)
        log_line(f"{strategy} applied for {name} — revision: {applied_revision}")

        deadline = time.time() + 60
        while time.time() < deadline:
            try:
                response = requests.get(f"{url}/health", timeout=5)
                if response.ok and response.json().get("status") == "healthy":
                    recovery_time = round(time.time() - start, 2)
                    log_line(f"Successfully healed {name} in {recovery_time}s ({strategy})")
                    log_event(
                        name, "heal_success", strategy=strategy,
                        recovery_time_seconds=recovery_time,
                        detail=f"revision={applied_revision}"
                    )
                    return True, recovery_time
            except requests.RequestException:
                pass
            time.sleep(3)

        raise RuntimeError("service did not become healthy within 60 seconds")
    except Exception as e:
        recovery_time = round(time.time() - start, 2)
        log_line(f"Healing failed for {name} using {strategy}: {str(e)}")
        log_event(
            name, "heal_failed", strategy=strategy,
            recovery_time_seconds=recovery_time,
            detail=str(e)[:500]
        )
        return False, recovery_time