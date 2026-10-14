import threading

from sqlalchemy import create_engine, Column, Integer, String, Numeric, DateTime
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy.sql import func
from dotenv import load_dotenv
import os
from sqlalchemy import create_engine, Column, Integer, String, Numeric, DateTime, Boolean

# .env lives in this same folder (database/), so point at it explicitly
# rather than relying on load_dotenv() finding it via the current working directory
load_dotenv(dotenv_path=os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env'))

DATABASE_URL = os.getenv("DATABASE_URL")

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=300,
    connect_args={"sslmode": "require"}
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class HealingEvent(Base):
    __tablename__ = "healing_events"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    service_name = Column(String, nullable=False)
    event_type = Column(String, nullable=False)
    strategy = Column(String, nullable=True)
    recovery_time_seconds = Column(Numeric, nullable=True)
    detail = Column(String, nullable=True)


def log_event(service_name, event_type, strategy=None, recovery_time_seconds=None, detail=None):
    """
    Writes one healing/chaos event row to Neon.
    Never raises — a DB hiccup should not crash the healer or chaos engine.
    """
    db = SessionLocal()
    try:
        event = HealingEvent(
            service_name=service_name,
            event_type=event_type,
            strategy=strategy,
            recovery_time_seconds=recovery_time_seconds,
            detail=detail,
        )
        db.add(event)
        db.commit()
    except Exception as e:
        print(f"[events_db] Failed to log event: {e}")
        db.rollback()
    finally:
        db.close()

class BanditLog(Base):
    __tablename__ = "bandit_log"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    action = Column(String, nullable=False)
    strategy = Column(String, nullable=False)
    score = Column(Numeric, nullable=False)
    confidence_bonus = Column(Numeric, nullable=True)
    uses = Column(Integer, nullable=False)
    drifted = Column(Boolean, default=False)
    recovery_time_seconds = Column(Numeric, nullable=True)
    service_name = Column(String, nullable=True)


def log_bandit_event(action, strategy, score, uses, confidence_bonus=None,
                      drifted=False, recovery_time_seconds=None, service_name=None):
    """
    Logs one bandit decision or score update to Neon.
    Never raises — a DB hiccup should not interrupt the bandit's actual logic.
    """
    db = SessionLocal()
    try:
        entry = BanditLog(
            action=action,
            strategy=strategy,
            score=score,
            confidence_bonus=confidence_bonus,
            uses=uses,
            drifted=drifted,
            recovery_time_seconds=recovery_time_seconds,
            service_name=service_name,
        )
        db.add(entry)
        db.commit()
    except Exception as e:
        print(f"[events_db] Failed to log bandit event: {e}")
        db.rollback()
    finally:
        db.close()

class HealthCheck(Base):
    __tablename__ = "health_checks"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    service_name = Column(String, nullable=False)
    status = Column(String, nullable=False)
    latency_ms = Column(Numeric, nullable=True)


def log_health_check(service_name, status, latency_ms=None):
    """
    Writes one monitor reading to Neon on a background thread, so a slow or
    failing database can never delay the monitoring loop. Never raises.
    """
    def _write():
        db = SessionLocal()
        try:
            db.add(HealthCheck(service_name=service_name, status=status, latency_ms=latency_ms))
            db.commit()
        except Exception as e:
            print(f"[events_db] Failed to log health check: {e}")
            db.rollback()
        finally:
            db.close()

    threading.Thread(target=_write, daemon=True).start()