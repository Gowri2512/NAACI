import requests
import random
import time
import os
import sys
from datetime import datetime

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from database.events_db import log_event

SERVICES = {
    "auth_service":  "https://auth-service.ambitiousbush-cb3ead78.centralindia.azurecontainerapps.io",
    "user_service":  "https://user-service.ambitiousbush-cb3ead78.centralindia.azurecontainerapps.io",
    "data_service":  "https://data-service.ambitiousbush-cb3ead78.centralindia.azurecontainerapps.io",
    "api_gateway":   "https://api-gateway.ambitiousbush-cb3ead78.centralindia.azurecontainerapps.io"
}

MIN_INTERVAL = 30
MAX_INTERVAL = 90

LOG_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    '..', 'logs', 'chaos.log'
)

def log_line(message):
    timestamp = datetime.now().strftime("%H:%M:%S")
    formatted = f"[{timestamp}] {message}"
    print(formatted)
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    with open(LOG_FILE, 'a') as f:
        f.write(formatted + '\n')

def crash_random_service():
    name = random.choice(list(SERVICES.keys()))
    url = SERVICES[name]

    # Don't crash a service that's already down or mid-heal
    try:
        health_check = requests.get(f"{url}/health", timeout=5)
        if not health_check.ok or health_check.json().get("status") != "healthy":
            log_line(f"CHAOS SKIPPED - {name} is not currently healthy, skipping this cycle")
            return
    except requests.RequestException:
        log_line(f"CHAOS SKIPPED - {name} unreachable, skipping this cycle")
        return

    try:
        response = requests.post(f"{url}/crash", timeout=10)
        if response.status_code == 503:
            detail = "HTTP 503; request may have reached an unavailable replica, not retrying"
            log_line(f"CHAOS MISSED - {name}: {detail}")
            log_event(name, "crash_missed", detail=detail)
        elif response.status_code >= 400:
            log_line(f"CHAOS FAILED - {name} returned {response.status_code}: {response.text[:200]}")
            log_event(name, "crash_failed", detail=f"status={response.status_code}")
        else:
            log_line(f"CHAOS TRIGGERED - crashed {name} (status {response.status_code})")
            log_event(name, "crash_triggered", detail=f"status={response.status_code}")
    except Exception as e:
        detail = str(e)[:500]
        log_line(f"CHAOS OUTCOME UNKNOWN - {name}: {detail}; not retrying")
        log_event(name, "crash_indeterminate", detail=detail)

def chaos_loop():
    log_line("Chaos engine started - will crash a random service periodically")
    print("-" * 60)
    while True:
        wait = random.randint(MIN_INTERVAL, MAX_INTERVAL)
        log_line(f"Next chaos event in {wait}s")
        time.sleep(wait)
        crash_random_service()
        print("-" * 60)

if __name__ == "__main__":
    chaos_loop()