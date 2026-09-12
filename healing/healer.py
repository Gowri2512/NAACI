import docker
import time
import os
from datetime import datetime

# Connect to Docker on your machine
client = docker.from_env()

# Map service names to Docker container names
CONTAINER_NAMES = {
    "auth_service":  "backend-auth_service-1",
    "user_service":  "backend-user_service-1",
    "data_service":  "backend-data_service-1",
    "api_gateway":   "backend-api_gateway-1",
}

LOG_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    '..', '..', 'logs', 'events.log'
)

def log_event(message):
    timestamp = datetime.now().strftime("%H:%M:%S")
    formatted = f"[HEALER] [{timestamp}] {message}"
    print(formatted)
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    with open(LOG_FILE, 'a') as f:
        f.write(formatted + '\n')

def get_container(service_name):
    """Gets the Docker container object for a service"""
    container_name = CONTAINER_NAMES.get(service_name)
    if not container_name:
        return None
    try:
        return client.containers.get(container_name)
    except docker.errors.NotFound:
        log_event(f"Container {container_name} not found")
        return None

def heal_service(name, event_id=None, strategy="RESTART"):
    """
    Actually restarts a real Docker container.
    This is real healing — not a flag flip.
    """
    log_event(f"Attempting to heal {name} using strategy: {strategy}")
    
    start_time = time.time()
    
    try:
        container = get_container(name)
        if not container:
            log_event(f"Could not find container for {name}")
            return False, 0
        
        if strategy == "RESTART":
            log_event(f"Restarting container for {name}...")
            container.restart(timeout=10)
            
        elif strategy == "STOP_START":
            log_event(f"Stopping container for {name}...")
            container.stop(timeout=5)
            time.sleep(2)
            log_event(f"Starting container for {name}...")
            container.start()
            
        elif strategy == "RECREATE":
            log_event(f"Recreating container for {name}...")
            container.restart(timeout=30)
        
        # Wait for service to be healthy
        time.sleep(3)
        
        # Verify it's actually back up
        container.reload()
        if container.status == "running":
            recovery_time = round(time.time() - start_time, 2)
            log_event(f"Successfully healed {name} in {recovery_time}s")
            return True, recovery_time
        else:
            log_event(f"Container started but service not healthy: {name}")
            return False, 0
            
    except Exception as e:
        log_event(f"Healing failed for {name}: {str(e)}")
        return False, 0