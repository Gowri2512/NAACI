import os
import subprocess
import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_SERVICE_ROOT = PROJECT_ROOT / "backend" / "data_service"


class DataServiceTimestampTests(unittest.TestCase):
    def test_health_api_serializes_naive_and_aware_datetimes_as_utc(self):
        script = r"""
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import dotenv
import sqlalchemy
from sqlalchemy.pool import StaticPool

os.environ["DATABASE_URL"] = "sqlite://"
dotenv.load_dotenv = lambda *_args, **_kwargs: False
isolated_engine = sqlalchemy.create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
sqlalchemy.create_engine = lambda *_args, **_kwargs: isolated_engine

import main

class Query:
    def __init__(self, rows):
        self.rows = rows

    def filter(self, expression):
        service_name = expression.right.value
        self.rows = [
            row for row in self.rows
            if row.service_name == service_name
        ]
        return self

    def order_by(self, *_args):
        return self

    def limit(self, _count):
        return self

    def all(self):
        return list(self.rows)

class Database:
    def __init__(self, rows):
        self.rows = rows

    def query(self, _model):
        return Query(self.rows)

naive = datetime(2026, 1, 2, 4, 5, 6)
aware = datetime(
    2026, 1, 2, 10, 35, 6,
    tzinfo=timezone(timedelta(hours=5, minutes=30)),
)
payload = main.get_health_status(db=Database([
    SimpleNamespace(
        service_name="auth_service",
        timestamp=naive,
        status="healthy",
        latency_ms=1.5,
    ),
    SimpleNamespace(
        service_name="data_service",
        timestamp=aware,
        status="healthy",
        latency_ms=2.5,
    ),
]))
services = {row["service_name"]: row for row in payload["services"]}
assert services["auth_service"]["timestamp"] == "2026-01-02T04:05:06+00:00"
assert services["data_service"]["timestamp"] == "2026-01-02T05:05:06+00:00"
assert payload["history"]["auth_service"][0]["timestamp"].endswith("+00:00")
assert payload["history"]["data_service"][0]["timestamp"].endswith("+00:00")
assert main._utc_isoformat(None) is None
isolated_engine.dispose()
"""
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=str(DATA_SERVICE_ROOT),
            env={**os.environ, "DATABASE_URL": "sqlite://"},
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(
            result.returncode,
            0,
            msg=f"Isolated timestamp test failed:\n{result.stdout}\n{result.stderr}",
        )


if __name__ == "__main__":
    unittest.main()
