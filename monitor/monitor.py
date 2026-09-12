import requests
import time
import os
import sys
import docker
from datetime import datetime

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from healing.healer import heal_service
from evolution.bandit import select_strategy, update_score

# Docker client to watch real containers
docker_client = docker.from_env()

SERVICES = {
    "auth_service": "http://127.0.0.1:8001",
    "user_service": "http://127.0.0.1:8002",
    "data_service": "http://127.0.0.1:8003",
    "api_gateway":  "http://127.0.0.1:8000"
}

CHECK_INTERVAL = 3
LOG_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    '..', '..', 'logs', 'events.log'
)

service_status = {name: "healthy" for name in SERVICES}
last_healed = {name: 0 for name in SERVICES}
HEAL_COOLDOWN = 15

def log_event(message):
    timestamp = datetime.now().strftime("%H:%M:%S")
    formatted = f"[{timestamp}] {message}"
    print(formatted)
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    with open(LOG_FILE, 'a') as f:
        f.write(formatted + '\n')

def check_service(name, url):
    try:
        start = time.time()
        response = requests.get(f"{url}/health", timeout=3)
        latency = round((time.time() - start) * 1000, 2)
        data = response.json()
        return {"status": data.get("status", "unknown"), "latency_ms": latency}
    except requests.exceptions.ConnectionError:
        return {"status": "unreachable", "latency_ms": None}
    except requests.exceptions.Timeout:
        return {"status": "timeout", "latency_ms": None}

def monitor_loop():
    log_event("Real Monitor started — watching Docker containers...")
    print("-" * 60)

    while True:
        for name, url in SERVICES.items():
            result = check_service(name, url)
            current_status = result["status"]
            previous_status = service_status[name]

            if current_status != previous_status:
                if current_status in ["crashed", "unreachable", "timeout"]:
                    log_event(f"FAILURE DETECTED — {name} is {current_status}")

                    time_since_heal = time.time() - last_healed[name]
                    if time_since_heal < HEAL_COOLDOWN:
                        log_event(f"Cooldown active for {name}")
                    else:
                        # Ask bandit which strategy to use
                        strategy = select_strategy()
                        log_event(f"Triggering healer for {name} with strategy: {strategy}")

                        success, recovery_time = heal_service(name, strategy=strategy)
                        last_healed[name] = time.time()

                        # Update bandit scores
                        update_score(strategy, recovery_time, success, service_name=name)

                    service_status[name] = current_status

                else:
                    log_event(f"RECOVERY DETECTED — {name} is back to {current_status}")
                    service_status[name] = current_status

            else:
                latency = result["latency_ms"]
                if latency:
                    log_event(f"{name} — {current_status} ({latency}ms)")

        print("-" * 60)
        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    monitor_loop()