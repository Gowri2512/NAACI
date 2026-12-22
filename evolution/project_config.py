import os
from pathlib import Path

from dotenv import dotenv_values


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SHARED_CONFIGURATION_VARIABLES = {
    "SECRET_KEY",
    "INTERNAL_EVENT_TOKEN",
    "CHAOS_OPERATOR_EMAILS",
    "CHAOS_CONTROLLER_ENABLED",
    "CHAOS_CONTROLLER_BIND_ADDRESS",
    "CHAOS_CONTROLLER_ALLOWED_CIDR",
    "CHAOS_CONTROLLER_PORT",
    "REAL_CHAOS_ENABLED",
    "AUTO_CHAOS_ENABLED",
}


def load_project_environment(env_path=None):
    """Load shared project settings without overriding process configuration."""
    config_path = Path(env_path) if env_path is not None else PROJECT_ROOT / ".env"
    for key, value in dotenv_values(config_path).items():
        if key in SHARED_CONFIGURATION_VARIABLES and value is not None:
            os.environ.setdefault(key, value)
