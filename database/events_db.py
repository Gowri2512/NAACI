import threading
import json
import queue
from datetime import datetime, timezone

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
FALLBACK_LOG = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..",
    "logs",
    "resilience-events.jsonl",
)
_fallback_lock = threading.Lock()

engine = (
    create_engine(
        DATABASE_URL,
        pool_timeout=3,
        pool_pre_ping=True,
        pool_recycle=300,
        connect_args={"sslmode": "require", "connect_timeout": 3},
    )
    if DATABASE_URL
    else None
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def _report_event_error(message):
    try:
        print(f"[events_db] {message}", flush=True)
    except Exception:
        pass


def _append_fallback_event(event):
    try:
        os.makedirs(os.path.dirname(FALLBACK_LOG), exist_ok=True)
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **event,
        }
        with _fallback_lock:
            with open(FALLBACK_LOG, "a", encoding="utf-8") as file:
                file.write(json.dumps(record, default=str) + "\n")
        return True
    except Exception:
        _report_event_error("Could not write local fallback event.")
        return False


def _close_session(db):
    if db is None:
        return True
    try:
        db.close()
        return True
    except Exception as exc:
        _report_event_error(
            f"Could not close database session ({type(exc).__name__})."
        )
        return False


def _rollback_session(db):
    if db is None:
        return True
    try:
        db.rollback()
        return True
    except Exception as exc:
        _report_event_error(
            f"Could not roll back database session ({type(exc).__name__})."
        )
        return False


class HealingEvent(Base):
    __tablename__ = "healing_events"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    service_name = Column(String, nullable=False)
    event_type = Column(String, nullable=False)
    strategy = Column(String, nullable=True)
    recovery_time_seconds = Column(Numeric, nullable=True)
    healing_duration_seconds = Column(Numeric, nullable=True)
    detail = Column(String, nullable=True)


HEALING_EVENT_QUEUE_CAPACITY = 256


class HealingEventWriter:
    def __init__(
        self,
        session_factory,
        fallback_writer,
        queue_capacity=HEALING_EVENT_QUEUE_CAPACITY,
        thread_factory=threading.Thread,
    ):
        if queue_capacity < 1:
            raise ValueError("Healing-event queue capacity must be positive")

        self._queue = queue.Queue(maxsize=queue_capacity)
        self._session_factory = session_factory
        self._fallback_writer = fallback_writer
        self._thread_factory = thread_factory
        self._lock = threading.RLock()
        self._thread = None
        self._accepting = True
        self._worker_status = "not_started"
        self._in_flight = 0
        self._submitted_count = 0
        self._rejected_count = 0
        self._committed_count = 0
        self._database_failure_count = 0
        self._queue_full_count = 0
        self._fallback_success_count = 0
        self._fallback_failure_count = 0
        self._persistence_failure_count = 0
        self._last_error_category = None

    def _start_worker_locked(self):
        if self._worker_status == "failed":
            return False
        if self._thread is not None and self._thread.is_alive():
            return True

        self._worker_status = "starting"
        try:
            worker = self._thread_factory(
                target=self._run,
                name="healing-event-writer",
                daemon=False,
            )
            self._thread = worker
            worker.start()
        except Exception as exc:
            self._thread = None
            self._worker_status = "failed"
            self._last_error_category = "worker_start_failed"
            _report_event_error(
                f"Healing-event writer could not start ({type(exc).__name__})."
            )
            return False
        return True

    def _persist_fallback(self, record):
        error_type = None
        try:
            persisted = self._fallback_writer(record)
        except Exception as exc:
            persisted = False
            error_type = type(exc).__name__
        if not persisted:
            with self._lock:
                self._fallback_failure_count += 1
                self._persistence_failure_count += 1
                self._last_error_category = "fallback_write_failed"
            failure_detail = (
                f" ({error_type})" if error_type else ""
            )
            _report_event_error(
                f"Healing-event fallback write failed{failure_detail}."
            )
            return False

        with self._lock:
            self._fallback_success_count += 1
        return True

    def _write_record(self, record):
        db = None
        try:
            db = self._session_factory()
            db.add(
                HealingEvent(
                    timestamp=record["timestamp"],
                    service_name=record["service_name"],
                    event_type=record["event_type"],
                    strategy=record["strategy"],
                    recovery_time_seconds=record["recovery_time_seconds"],
                    healing_duration_seconds=record["healing_duration_seconds"],
                    detail=record["detail"],
                )
            )
            db.commit()
        except Exception as exc:
            with self._lock:
                self._database_failure_count += 1
                self._last_error_category = "database_write_failed"
            _report_event_error(
                f"Healing-event database write failed ({type(exc).__name__})."
            )
            _rollback_session(db)
            return self._persist_fallback({
                "record_type": "healing_event",
                **record,
            })
        else:
            with self._lock:
                self._committed_count += 1
            return True
        finally:
            _close_session(db)

    def _drain_to_fallback(self):
        while True:
            try:
                record = self._queue.get_nowait()
            except queue.Empty:
                return
            try:
                self._persist_fallback({
                    "record_type": "healing_event",
                    **record,
                })
            finally:
                self._queue.task_done()

    def _count_rejection_locked(self, category):
        self._rejected_count += 1
        self._persistence_failure_count += 1
        self._last_error_category = category
        if category == "queue_full":
            self._queue_full_count += 1

    def _report_rejection(self, category):
        _report_event_error(
            f"Healing-event submission rejected ({category}); "
            "event was not persisted."
        )

    def _run(self):
        normal_exit = False
        try:
            with self._lock:
                self._worker_status = (
                    "stopping" if not self._accepting else "running"
                )

            while True:
                try:
                    record = self._queue.get(timeout=0.05)
                except queue.Empty:
                    with self._lock:
                        if not self._accepting:
                            self._worker_status = "stopped"
                            normal_exit = True
                            return
                    continue

                with self._lock:
                    self._in_flight += 1
                try:
                    self._write_record(record)
                except BaseException as exc:
                    with self._lock:
                        self._worker_status = "failed"
                        self._last_error_category = "worker_interrupted"
                    _report_event_error(
                        f"Healing-event writer stopped unexpectedly "
                        f"({type(exc).__name__})."
                    )
                    self._persist_fallback({
                        "record_type": "healing_event",
                        **record,
                    })
                    raise
                finally:
                    with self._lock:
                        self._in_flight -= 1
                    self._queue.task_done()
        except BaseException:
            self._drain_to_fallback()
            raise
        finally:
            if not normal_exit:
                with self._lock:
                    self._worker_status = "failed"
                    if self._last_error_category is None:
                        self._last_error_category = "worker_terminated_unexpectedly"

    def submit(self, service_name, event_type, strategy=None,
               recovery_time_seconds=None, healing_duration_seconds=None,
               detail=None):
        record = {
            "timestamp": datetime.now(timezone.utc),
            "service_name": service_name,
            "event_type": event_type,
            "strategy": strategy,
            "recovery_time_seconds": recovery_time_seconds,
            "healing_duration_seconds": healing_duration_seconds,
            "detail": detail,
        }

        rejection_category = None
        with self._lock:
            self._submitted_count += 1
            if not self._accepting:
                rejection_category = "writer_closed"
            elif not self._start_worker_locked():
                rejection_category = "worker_unavailable"
            else:
                try:
                    self._queue.put_nowait(record)
                except queue.Full:
                    rejection_category = "queue_full"
                else:
                    return True
            self._count_rejection_locked(rejection_category)

        self._report_rejection(rejection_category)
        return False

    def diagnostics(self):
        with self._lock:
            return {
                "submitted_count": self._submitted_count,
                "rejected_count": self._rejected_count,
                "committed_count": self._committed_count,
                "database_failure_count": self._database_failure_count,
                "queue_full_count": self._queue_full_count,
                "fallback_success_count": self._fallback_success_count,
                "fallback_failure_count": self._fallback_failure_count,
                "persistence_failure_count": self._persistence_failure_count,
                "pending_queue_count": self._queue.qsize(),
                "worker_status": self._worker_status,
                "last_error_category": self._last_error_category,
            }

    def shutdown(self, timeout=10.0):
        timeout = max(0.0, float(timeout))
        with self._lock:
            self._accepting = False
            worker = self._thread
            if worker is None:
                if self._worker_status != "failed":
                    self._worker_status = "stopped"
                failed = self._persistence_failure_count
                return {
                    "completed": failed == 0,
                    "pending_records": 0,
                    "failed_records": failed,
                }
            if worker is threading.current_thread():
                raise RuntimeError(
                    "Healing-event writer cannot shut itself down"
                )
            if worker.is_alive() and self._worker_status != "failed":
                self._worker_status = "stopping"

        worker.join(timeout)
        with self._lock:
            pending = self._queue.qsize() + self._in_flight
            failed = self._persistence_failure_count
            completed = (
                not worker.is_alive()
                and pending == 0
                and failed == 0
                and self._worker_status != "failed"
            )
            if completed:
                self._worker_status = "stopped"
            return {
                "completed": completed,
                "pending_records": pending,
                "failed_records": failed,
            }


_healing_event_writer = HealingEventWriter(
    SessionLocal,
    _append_fallback_event,
)


def log_event(service_name, event_type, strategy=None, recovery_time_seconds=None,
              healing_duration_seconds=None, detail=None):
    """Queue a healing event without blocking monitor or healer work on the database."""
    try:
        return _healing_event_writer.submit(
            service_name,
            event_type,
            strategy=strategy,
            recovery_time_seconds=recovery_time_seconds,
            healing_duration_seconds=healing_duration_seconds,
            detail=detail,
        )
    except Exception as exc:
        _report_event_error(
            f"Healing-event submission failed ({type(exc).__name__})."
        )
        return False


def get_healing_event_persistence_status():
    return _healing_event_writer.diagnostics()


def shutdown_healing_event_writer(timeout=10.0):
    return _healing_event_writer.shutdown(timeout)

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


def log_bandit_events(events):
    """
    Persist a batch of bandit records in one transaction.

    Returns True only after commit; on failure, writes each record to the
    fallback log in input order and returns False.
    """
    try:
        records = [dict(event) for event in events]
    except Exception as exc:
        _report_event_error(
            f"Bandit event batch could not be prepared ({type(exc).__name__})."
        )
        return False

    if not records:
        _report_event_error("Bandit event batch was empty.")
        return False

    db = None
    try:
        db = SessionLocal()
        for event in records:
            db.add(BanditLog(
                action=event.get("action"),
                strategy=event.get("strategy"),
                score=event.get("score"),
                confidence_bonus=event.get("confidence_bonus"),
                uses=event.get("uses"),
                drifted=event.get("drifted", False),
                recovery_time_seconds=event.get("recovery_time_seconds"),
                service_name=event.get("service_name"),
            ))
        db.commit()
        return True
    except Exception as exc:
        _rollback_session(db)
        fallback_written = True
        # Batch order is preserved, but independent appends are not an atomic group.
        for event in records:
            event_written = _append_fallback_event({
                "record_type": "bandit_event",
                "action": event.get("action"),
                "strategy": event.get("strategy"),
                "score": event.get("score"),
                "confidence_bonus": event.get("confidence_bonus"),
                "uses": event.get("uses"),
                "drifted": event.get("drifted", False),
                "recovery_time_seconds": event.get("recovery_time_seconds"),
                "service_name": event.get("service_name"),
            })
            fallback_written = event_written and fallback_written
        _report_event_error(
            f"Bandit database batch persistence failed ({type(exc).__name__})."
        )
        fallback_status = (
            "All Bandit events saved to fallback log."
            if fallback_written
            else "One or more Bandit fallback writes failed."
        )
        _report_event_error(fallback_status)
        return False
    finally:
        _close_session(db)


def log_bandit_event(action, strategy, score, uses, confidence_bonus=None,
                      drifted=False, recovery_time_seconds=None, service_name=None):
    """Persist one bandit event using the synchronous batch implementation."""
    return log_bandit_events([{
        "action": action,
        "strategy": strategy,
        "score": score,
        "uses": uses,
        "confidence_bonus": confidence_bonus,
        "drifted": drifted,
        "recovery_time_seconds": recovery_time_seconds,
        "service_name": service_name,
    }])


class HealthCheck(Base):
    __tablename__ = "health_checks"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    service_name = Column(String, nullable=False)
    status = Column(String, nullable=False)
    latency_ms = Column(Numeric, nullable=True)


HEALTH_CHECK_QUEUE_CAPACITY = 256


def _append_health_check_fallback(record):
    os.makedirs(os.path.dirname(FALLBACK_LOG), exist_ok=True)
    fallback_record = {
        "timestamp": record["timestamp"].isoformat(),
        "record_type": "health_check",
        "service_name": record["service_name"],
        "status": record["status"],
        "latency_ms": record["latency_ms"],
    }
    with _fallback_lock:
        with open(FALLBACK_LOG, "a", encoding="utf-8") as file:
            file.write(json.dumps(fallback_record, default=str) + "\n")


class HealthCheckWriter:
    def __init__(
        self,
        session_factory,
        fallback_writer,
        queue_capacity=HEALTH_CHECK_QUEUE_CAPACITY,
        thread_factory=threading.Thread,
    ):
        if queue_capacity < 1:
            raise ValueError("Health-check queue capacity must be positive")

        self._queue = queue.Queue(maxsize=queue_capacity)
        self._session_factory = session_factory
        self._fallback_writer = fallback_writer
        self._thread_factory = thread_factory
        self._lock = threading.RLock()
        self._thread = None
        self._accepting = True
        self._worker_status = "not_started"
        self._in_flight = 0
        self._submitted_count = 0
        self._dropped_count = 0
        self._committed_count = 0
        self._database_failure_count = 0
        self._queue_full_count = 0
        self._fallback_success_count = 0
        self._fallback_failure_count = 0
        self._persistence_failure_count = 0
        self._last_error_category = None

    def _set_error(self, category):
        with self._lock:
            self._last_error_category = category

    def _start_worker_locked(self):
        if self._worker_status == "failed":
            return False
        if self._thread is not None and self._thread.is_alive():
            return True

        self._worker_status = "starting"
        try:
            worker = self._thread_factory(
                target=self._run,
                name="health-check-writer",
                daemon=False,
            )
            self._thread = worker
            worker.start()
        except Exception:
            self._thread = None
            self._worker_status = "failed"
            self._last_error_category = "worker_start_failed"
            return False
        return True

    def _write_fallback(self, record):
        try:
            self._fallback_writer(record)
        except Exception:
            with self._lock:
                self._fallback_failure_count += 1
                self._last_error_category = "fallback_write_failed"
            print(
                "[events_db] Health-check persistence failed "
                "(fallback_write_failed).",
                flush=True,
            )
            return False

        with self._lock:
            self._fallback_success_count += 1
        return True

    def _persist_with_fallback(self, record):
        persisted = self._write_fallback(record)
        if not persisted:
            with self._lock:
                self._persistence_failure_count += 1
        return persisted

    def _count_dropped_sample_locked(self, category):
        self._dropped_count += 1
        self._persistence_failure_count += 1
        self._last_error_category = category
        if category == "queue_full":
            self._queue_full_count += 1

    def submit(self, service_name, status, latency_ms=None, observed_at=None):
        observed_at = observed_at or datetime.now(timezone.utc)
        if observed_at.tzinfo is None:
            observed_at = observed_at.replace(tzinfo=timezone.utc)
        else:
            observed_at = observed_at.astimezone(timezone.utc)

        record = {
            "timestamp": observed_at,
            "service_name": service_name,
            "status": status,
            "latency_ms": latency_ms,
        }

        rejection_category = None
        with self._lock:
            self._submitted_count += 1
            if not self._accepting:
                rejection_category = "writer_closed"
            elif not self._start_worker_locked():
                rejection_category = "worker_unavailable"
            else:
                try:
                    self._queue.put_nowait(record)
                except queue.Full:
                    rejection_category = "queue_full"
                else:
                    return True
            self._count_dropped_sample_locked(rejection_category)
        return False

    def _write_record(self, record):
        db = None
        try:
            db = self._session_factory()
            db.add(
                HealthCheck(
                    timestamp=record["timestamp"],
                    service_name=record["service_name"],
                    status=record["status"],
                    latency_ms=record["latency_ms"],
                )
            )
            db.commit()
        except Exception:
            with self._lock:
                self._database_failure_count += 1
                self._last_error_category = "database_write_failed"
            if db is not None:
                try:
                    db.rollback()
                except Exception:
                    self._set_error("database_rollback_failed")
            return self._persist_with_fallback(record)
        except BaseException:
            if db is not None:
                try:
                    db.rollback()
                except Exception:
                    self._set_error("database_rollback_failed")
            raise
        else:
            with self._lock:
                self._committed_count += 1
            return True
        finally:
            if db is not None:
                try:
                    db.close()
                except Exception:
                    self._set_error("database_session_close_failed")
                    print(
                        "[events_db] Health-check session cleanup failed "
                        "(database_session_close_failed).",
                        flush=True,
                    )

    def _run(self):
        normal_exit = False
        try:
            with self._lock:
                self._worker_status = (
                    "stopping" if not self._accepting else "running"
                )

            while True:
                try:
                    record = self._queue.get(timeout=0.05)
                except queue.Empty:
                    with self._lock:
                        if not self._accepting:
                            self._worker_status = "stopped"
                            normal_exit = True
                            return
                    continue

                with self._lock:
                    self._in_flight += 1
                try:
                    self._write_record(record)
                except BaseException:
                    with self._lock:
                        self._persistence_failure_count += 1
                        self._last_error_category = "worker_interrupted"
                    raise
                finally:
                    with self._lock:
                        self._in_flight -= 1
                    self._queue.task_done()
        finally:
            if not normal_exit:
                with self._lock:
                    self._worker_status = "failed"
                    if self._last_error_category is None:
                        self._last_error_category = "worker_terminated_unexpectedly"

    def diagnostics(self):
        with self._lock:
            return {
                "submitted_count": self._submitted_count,
                "dropped_count": self._dropped_count,
                "committed_count": self._committed_count,
                "database_failure_count": self._database_failure_count,
                "queue_full_count": self._queue_full_count,
                "fallback_success_count": self._fallback_success_count,
                "fallback_failure_count": self._fallback_failure_count,
                "persistence_failure_count": self._persistence_failure_count,
                "pending_queue_count": self._queue.qsize(),
                "worker_status": self._worker_status,
                "last_error_category": self._last_error_category,
            }

    def shutdown(self, timeout=10.0):
        timeout = max(0.0, float(timeout))
        with self._lock:
            self._accepting = False
            worker = self._thread
            if worker is None:
                if self._worker_status != "failed":
                    self._worker_status = "stopped"
                failed = self._persistence_failure_count
                return {
                    "completed": failed == 0,
                    "pending_records": 0,
                    "failed_records": failed,
                }
            if worker.is_alive() and self._worker_status != "failed":
                self._worker_status = "stopping"

        worker.join(timeout)
        with self._lock:
            pending = self._queue.qsize() + self._in_flight
            failed = self._persistence_failure_count
            completed = (
                not worker.is_alive()
                and pending == 0
                and failed == 0
                and self._worker_status != "failed"
            )
            if completed:
                self._worker_status = "stopped"
            return {
                "completed": completed,
                "pending_records": pending,
                "failed_records": failed,
            }


_health_check_writer = HealthCheckWriter(
    SessionLocal,
    _append_health_check_fallback,
)


def log_health_check(service_name, status, latency_ms=None, observed_at=None):
    """Queue a monitor reading; return False only when it could not be persisted."""
    return _health_check_writer.submit(
        service_name,
        status,
        latency_ms,
        observed_at=observed_at,
    )


def get_health_check_persistence_status():
    return _health_check_writer.diagnostics()


def shutdown_health_check_writer(timeout=10.0):
    return _health_check_writer.shutdown(timeout)