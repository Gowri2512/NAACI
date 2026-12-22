import os
import subprocess
import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_SERVICE_ROOT = PROJECT_ROOT / "backend" / "data_service"


class BanditDashboardTests(unittest.TestCase):
    def test_dashboard_uses_recovery_update_without_another_selection(self):
        script = r"""
import os
from datetime import datetime, timezone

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
from database import SessionLocal
from models import BanditLog

session = SessionLocal()
decision_time = datetime(2026, 12, 22, 16, 0, tzinfo=timezone.utc)
session.add_all([
    BanditLog(
        timestamp=decision_time,
        action="ucb",
        strategy="STOP_START",
        score=0.56,
        uses=3,
        confidence_bonus=0.21,
    ),
    BanditLog(
        timestamp=decision_time,
        action="select",
        strategy="STOP_START",
        score=0.56,
        uses=3,
        confidence_bonus=0.21,
    ),
    BanditLog(
        timestamp=datetime(2026, 12, 22, 16, 1, tzinfo=timezone.utc),
        action="update",
        strategy="STOP_START",
        score=0.7,
        uses=4,
    ),
])
session.commit()
payload = main.get_bandit_status(db=session)
strategy = next(
    item for item in payload["strategies"]
    if item["strategy"] == "STOP_START"
)
assert strategy["score"] == 0.7, strategy
assert strategy["uses"] == 4, strategy
assert strategy["confidence_bonus"] == 0.21, strategy
assert strategy["times_picked"] == 1, strategy
assert len(payload["history"]) == 1, payload["history"]
session.close()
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
            msg=f"Isolated data-service API test failed:\n{result.stdout}\n{result.stderr}",
        )


if __name__ == "__main__":
    unittest.main()
