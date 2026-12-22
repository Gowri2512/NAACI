import time
import requests
from database.events_db import log_health_check

SERVICES = {
    "auth_service": "https://auth-service.ambitiousbush-cb3ead78.centralindia.azurecontainerapps.io",
    "user_service": "https://user-service.ambitiousbush-cb3ead78.centralindia.azurecontainerapps.io",
    "data_service": "https://data-service.ambitiousbush-cb3ead78.centralindia.azurecontainerapps.io",
    "api_gateway": "https://api-gateway.ambitiousbush-cb3ead78.centralindia.azurecontainerapps.io",
}

INTERVAL_SECONDS = 30

print("Monitor-only mode started. Healing and chaos are disabled.")

while True:
    for name, url in SERVICES.items():
        start = time.perf_counter()
        try:
            response = requests.get(f"{url}/health", timeout=10)
            latency_ms = round((time.perf_counter() - start) * 1000, 2)

            if response.ok:
                status = response.json().get("status", "unknown")
            else:
                status = "unhealthy"

        except requests.exceptions.Timeout:
            status, latency_ms = "timeout", None
        except requests.exceptions.ConnectionError:
            status, latency_ms = "unreachable", None
        except Exception as exc:
            status, latency_ms = "error", None
            print(f"{name}: {type(exc).__name__}: {exc}")

        log_health_check(name, status, latency_ms)
        print(f"{name}: {status}, latency_ms={latency_ms}")

    time.sleep(INTERVAL_SECONDS)
