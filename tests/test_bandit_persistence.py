import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

with (
    patch.object(dotenv, "load_dotenv", return_value=False),
    patch.dict(os.environ, {"DATABASE_URL": ""}),
):
    from database import events_db
    from evolution import bandit


class BanditScoreUpdateTests(unittest.TestCase):
    def write_initial_scores(self, path, strategy="STOP_START"):
        path.write_text(
            json.dumps({
                strategy: {
                    "score": 0.5,
                    "uses": 2,
                    "total_time": 10.0,
                    "wins": 1,
                    "history": [0.2],
                },
            }),
            encoding="utf-8",
        )

    def assert_updated_scores(self, path, strategy="STOP_START"):
        scores = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(scores[strategy], {
            "score": 0.56,
            "uses": 3,
            "total_time": 17.5,
            "wins": 2,
            "history": [0.2, 0.7],
        })

    def assert_update_logged(self, log_bandit_event, strategy="STOP_START"):
        log_bandit_event.assert_called_once()
        args, kwargs = log_bandit_event.call_args
        self.assertEqual(args[:2], ("update", strategy))
        self.assertAlmostEqual(args[2], 0.56)
        self.assertEqual(args[3], 3)
        self.assertEqual(kwargs, {
            "drifted": False,
            "recovery_time_seconds": 7.5,
            "service_name": "user_service",
        })

    def create_test_session_factory(self):
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        events_db.BanditLog.__table__.create(engine)
        self.addCleanup(engine.dispose)
        return sessionmaker(bind=engine)

    def selection_events(self):
        return [
            {
                "action": "ucb",
                "strategy": "RESTART",
                "score": 0.31,
                "uses": 7,
                "confidence_bonus": 0.15,
                "drifted": False,
                "recovery_time_seconds": None,
                "service_name": None,
            },
            {
                "action": "ucb",
                "strategy": "STOP_START",
                "score": 0.52,
                "uses": 4,
                "confidence_bonus": 0.21,
                "drifted": False,
                "recovery_time_seconds": None,
                "service_name": None,
            },
            {
                "action": "ucb",
                "strategy": "RECREATE",
                "score": 0.73,
                "uses": 2,
                "confidence_bonus": 0.33,
                "drifted": False,
                "recovery_time_seconds": None,
                "service_name": None,
            },
            {
                "action": "select",
                "strategy": "RECREATE",
                "score": 0.73,
                "uses": 2,
                "confidence_bonus": 0.33,
                "drifted": False,
                "recovery_time_seconds": None,
                "service_name": None,
            },
        ]

    def assert_fallback_events(self, fallback_path, expected_events):
        records = [
            json.loads(line)
            for line in fallback_path.read_text(encoding="utf-8").splitlines()
        ]
        self.assertEqual(len(records), len(expected_events))
        for record, event in zip(records, expected_events):
            record.pop("timestamp")
            self.assertEqual(record, {
                "record_type": "bandit_event",
                **event,
            })

    def test_strategy_selection_batches_four_events_in_one_commit(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            score_path = Path(temp_dir) / "scores.json"
            session_factory = self.create_test_session_factory()
            sessions = []

            def tracked_session_factory():
                session = session_factory()
                session.commit = Mock(wraps=session.commit)
                session.close = Mock(wraps=session.close)
                sessions.append(session)
                return session

            batch_results = []

            def track_batch_result(events):
                result = events_db.log_bandit_events(events)
                batch_results.append(result)
                return result

            with (
                patch.object(bandit, "SCORES_FILE", str(score_path)),
                patch.object(events_db, "SessionLocal", tracked_session_factory),
                patch.object(bandit, "log_bandit_events", side_effect=track_batch_result),
                patch.object(bandit.random, "random", return_value=0.99),
                patch.object(bandit, "_print_status"),
            ):
                selected = bandit.select_strategy()

            self.assertEqual(selected, "RESTART")
            self.assertEqual(batch_results, [True])
            self.assertEqual(len(sessions), 1)
            sessions[0].commit.assert_called_once()
            sessions[0].close.assert_called_once()

            verify_session = session_factory()
            try:
                entries = (
                    verify_session.query(events_db.BanditLog)
                    .order_by(events_db.BanditLog.id)
                    .all()
                )
            finally:
                verify_session.close()

            self.assertEqual(len(entries), 4)
            self.assertEqual(
                [(entry.action, entry.strategy) for entry in entries],
                [
                    ("ucb", "RESTART"),
                    ("ucb", "STOP_START"),
                    ("ucb", "RECREATE"),
                    ("select", "RESTART"),
                ],
            )
            self.assertEqual(
                [float(entry.score) for entry in entries],
                [0.5, 0.5, 0.5, 0.5],
            )
            self.assertEqual([entry.uses for entry in entries], [0, 0, 0, 0])
            self.assertEqual(
                [float(entry.confidence_bonus) for entry in entries],
                [999.0, 999.0, 999.0, 999.0],
            )
            self.assertTrue(all(entry.drifted is False for entry in entries))
            self.assertTrue(
                all(entry.recovery_time_seconds is None for entry in entries)
            )
            self.assertTrue(all(entry.service_name is None for entry in entries))

    def test_random_floor_selection_batches_events_with_no_select_confidence(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            score_path = Path(temp_dir) / "scores.json"
            session_factory = self.create_test_session_factory()
            sessions = []
            batch_calls = []

            def tracked_session_factory():
                session = session_factory()
                session.commit = Mock(wraps=session.commit)
                sessions.append(session)
                return session

            def track_batch(events):
                batch_calls.append([dict(event) for event in events])
                return events_db.log_bandit_events(events)

            with (
                patch.object(bandit, "SCORES_FILE", str(score_path)),
                patch.object(events_db, "SessionLocal", tracked_session_factory),
                patch.object(bandit, "log_bandit_events", side_effect=track_batch),
                patch.object(bandit.random, "random", return_value=0.0),
                patch.object(
                    bandit.random,
                    "choice",
                    return_value="RECREATE",
                ) as choice,
                patch.object(bandit, "_print_status"),
            ):
                selected = bandit.select_strategy()

            self.assertEqual(selected, "RECREATE")
            choice.assert_called_once_with(["RESTART", "STOP_START", "RECREATE"])
            self.assertEqual(len(batch_calls), 1)
            self.assertEqual(len(batch_calls[0]), 4)
            self.assertEqual(
                [event["action"] for event in batch_calls[0]],
                ["ucb", "ucb", "ucb", "select"],
            )
            self.assertEqual(
                [event["strategy"] for event in batch_calls[0]],
                ["RESTART", "STOP_START", "RECREATE", "RECREATE"],
            )
            self.assertEqual(
                [event["confidence_bonus"] for event in batch_calls[0][:3]],
                [999.0, 999.0, 999.0],
            )
            self.assertNotIn("confidence_bonus", batch_calls[0][3])
            self.assertEqual(len(sessions), 1)
            sessions[0].commit.assert_called_once()

            verify_session = session_factory()
            try:
                entries = (
                    verify_session.query(events_db.BanditLog)
                    .order_by(events_db.BanditLog.id)
                    .all()
                )
            finally:
                verify_session.close()

            self.assertEqual(len(entries), 4)
            self.assertEqual(
                [entry.confidence_bonus for entry in entries],
                [999.0, 999.0, 999.0, None],
            )

    def test_bandit_update_is_persisted_to_isolated_database(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            score_path = Path(temp_dir) / "scores.json"
            self.write_initial_scores(score_path)
            session_factory = self.create_test_session_factory()

            with (
                patch.object(bandit, "SCORES_FILE", str(score_path)),
                patch.object(events_db, "SessionLocal", session_factory),
                patch("builtins.print"),
            ):
                result = bandit.update_score(
                    "STOP_START",
                    7.5,
                    True,
                    service_name="user_service",
                )

            self.assertAlmostEqual(result, 0.56)
            self.assert_updated_scores(score_path)

            session = session_factory()
            try:
                entry = session.query(events_db.BanditLog).one()
            finally:
                session.close()

            self.assertEqual(entry.action, "update")
            self.assertEqual(entry.strategy, "STOP_START")
            self.assertAlmostEqual(float(entry.score), 0.56)
            self.assertEqual(entry.uses, 3)
            self.assertFalse(entry.drifted)
            self.assertAlmostEqual(float(entry.recovery_time_seconds), 7.5)
            self.assertEqual(entry.service_name, "user_service")

    def test_logger_returns_success_after_commit(self):
        session_factory = self.create_test_session_factory()
        session = session_factory()

        with (
            patch.object(events_db, "SessionLocal", return_value=session),
            patch.object(session, "commit", wraps=session.commit) as commit,
            patch.object(session, "close", wraps=session.close) as close,
        ):
            result = events_db.log_bandit_event(
                "update",
                "STOP_START",
                0.56,
                3,
                drifted=False,
                recovery_time_seconds=7.5,
                service_name="user_service",
            )

        self.assertIs(result, True)
        commit.assert_called_once()
        close.assert_called_once()
        verify_session = session_factory()
        try:
            self.assertEqual(verify_session.query(events_db.BanditLog).count(), 1)
        finally:
            verify_session.close()

    def test_database_exception_is_observable_and_written_to_fallback(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            fallback_path = Path(temp_dir) / "bandit-events.jsonl"
            session_factory = self.create_test_session_factory()
            session = session_factory()

            with (
                patch.object(events_db, "SessionLocal", return_value=session),
                patch.object(events_db, "FALLBACK_LOG", str(fallback_path)),
                patch.object(
                    session,
                    "commit",
                    side_effect=RuntimeError("isolated database failure"),
                ) as commit,
                patch.object(session, "rollback", wraps=session.rollback) as rollback,
                patch.object(session, "close", wraps=session.close) as close,
                patch("builtins.print") as output,
            ):
                result = events_db.log_bandit_event(
                    "update",
                    "STOP_START",
                    0.56,
                    3,
                    drifted=False,
                    recovery_time_seconds=7.5,
                    service_name="user_service",
                )

            self.assertIs(result, False)
            commit.assert_called_once()
            rollback.assert_called_once()
            close.assert_called_once()
            self.assertTrue(
                any(
                    "database batch persistence failed (RuntimeError)"
                    in call.args[0]
                    for call in output.call_args_list
                )
            )
            self.assertTrue(
                any(
                    "saved to fallback log" in call.args[0]
                    for call in output.call_args_list
                )
            )
            verify_session = session_factory()
            try:
                self.assertEqual(verify_session.query(events_db.BanditLog).count(), 0)
            finally:
                verify_session.close()

            record = json.loads(fallback_path.read_text(encoding="utf-8"))
            self.assertEqual(record["record_type"], "bandit_event")
            self.assertEqual(record["action"], "update")
            self.assertEqual(record["strategy"], "STOP_START")
            self.assertEqual(record["score"], 0.56)
            self.assertEqual(record["uses"], 3)
            self.assertFalse(record["drifted"])
            self.assertEqual(record["recovery_time_seconds"], 7.5)
            self.assertEqual(record["service_name"], "user_service")

    def test_fallback_write_failure_returns_false_without_raising(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            fallback_path = Path(temp_dir) / "bandit-events.jsonl"
            fallback_path.mkdir()
            session_factory = self.create_test_session_factory()
            session = session_factory()

            with (
                patch.object(events_db, "SessionLocal", return_value=session),
                patch.object(events_db, "FALLBACK_LOG", str(fallback_path)),
                patch.object(
                    session,
                    "commit",
                    side_effect=RuntimeError("isolated database failure"),
                ),
                patch.object(session, "rollback", wraps=session.rollback),
                patch("builtins.print") as output,
            ):
                result = events_db.log_bandit_events(self.selection_events())

            self.assertIs(result, False)
            self.assertEqual(
                sum(
                    "Could not write local fallback event" in call.args[0]
                    for call in output.call_args_list
                ),
                4,
            )
            self.assertTrue(
                any("fallback writes failed" in call.args[0]
                    for call in output.call_args_list)
            )

    def test_rollback_failure_does_not_prevent_fallback(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            fallback_path = Path(temp_dir) / "bandit-events.jsonl"
            session_factory = self.create_test_session_factory()
            session = session_factory()

            with (
                patch.object(events_db, "SessionLocal", return_value=session),
                patch.object(events_db, "FALLBACK_LOG", str(fallback_path)),
                patch.object(
                    session,
                    "commit",
                    side_effect=RuntimeError("isolated database failure"),
                ),
                patch.object(
                    session,
                    "rollback",
                    side_effect=RuntimeError("isolated rollback failure"),
                ) as rollback,
                patch("builtins.print") as output,
            ):
                result = events_db.log_bandit_events(self.selection_events())

            self.assertIs(result, False)
            rollback.assert_called_once()
            self.assert_fallback_events(fallback_path, self.selection_events())
            self.assertTrue(
                any(
                    "Could not roll back database session (RuntimeError)"
                    in call.args[0]
                    for call in output.call_args_list
                )
            )

    def test_post_flush_commit_failure_rolls_back_batch_and_falls_back_in_order(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            fallback_path = Path(temp_dir) / "bandit-events.jsonl"
            session_factory = self.create_test_session_factory()
            session = session_factory()
            flushed_counts = []
            original_flush = session.flush

            def flush_then_fail_commit():
                original_flush()
                flushed_counts.append(
                    session.query(events_db.BanditLog).count()
                )
                raise RuntimeError("isolated post-flush commit failure")

            with (
                patch.object(events_db, "SessionLocal", return_value=session),
                patch.object(events_db, "FALLBACK_LOG", str(fallback_path)),
                patch.object(
                    session,
                    "commit",
                    side_effect=flush_then_fail_commit,
                ) as commit,
                patch.object(session, "rollback", wraps=session.rollback) as rollback,
                patch.object(session, "close", wraps=session.close) as close,
                patch("builtins.print"),
            ):
                result = events_db.log_bandit_events(self.selection_events())

            self.assertIs(result, False)
            commit.assert_called_once()
            self.assertEqual(flushed_counts, [4])
            rollback.assert_called_once()
            close.assert_called_once()

            verify_session = session_factory()
            try:
                self.assertEqual(
                    verify_session.query(events_db.BanditLog).count(),
                    0,
                )
            finally:
                verify_session.close()

            self.assert_fallback_events(fallback_path, self.selection_events())

    def test_close_failure_after_commit_preserves_success_result(self):
        session_factory = self.create_test_session_factory()
        session = session_factory()
        original_close = session.close

        def close_then_fail():
            original_close()
            raise RuntimeError("isolated close failure")

        with (
            patch.object(events_db, "SessionLocal", return_value=session),
            patch.object(session, "close", side_effect=close_then_fail) as close,
            patch("builtins.print") as output,
        ):
            result = events_db.log_bandit_events(self.selection_events())

        self.assertIs(result, True)
        close.assert_called_once()
        self.assertTrue(
            any(
                "Could not close database session (RuntimeError)" in call.args[0]
                for call in output.call_args_list
            )
        )
        verify_session = session_factory()
        try:
            self.assertEqual(verify_session.query(events_db.BanditLog).count(), 4)
        finally:
            verify_session.close()

    def test_reporting_failure_does_not_escape_logger(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            fallback_path = Path(temp_dir) / "bandit-events.jsonl"
            session_factory = self.create_test_session_factory()
            session = session_factory()

            with (
                patch.object(events_db, "SessionLocal", return_value=session),
                patch.object(events_db, "FALLBACK_LOG", str(fallback_path)),
                patch.object(
                    session,
                    "commit",
                    side_effect=RuntimeError("isolated database failure"),
                ),
                patch("builtins.print", side_effect=OSError("output unavailable")),
            ):
                result = events_db.log_bandit_events(self.selection_events())

            self.assertIs(result, False)
            self.assert_fallback_events(fallback_path, self.selection_events())

    def test_logging_errors_do_not_prevent_strategy_selection(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            score_path = Path(temp_dir) / "scores.json"
            fallback_path = Path(temp_dir) / "bandit-events.jsonl"
            session_factory = self.create_test_session_factory()
            sessions = []
            batch_results = []

            def fail_commit_session_factory():
                session = session_factory()
                session.commit = Mock(
                    side_effect=RuntimeError("isolated database failure")
                )
                session.rollback = Mock(wraps=session.rollback)
                session.close = Mock(wraps=session.close)
                sessions.append(session)
                return session

            def track_batch_result(events):
                result = events_db.log_bandit_events(events)
                batch_results.append(result)
                return result

            with (
                patch.object(bandit, "SCORES_FILE", str(score_path)),
                patch.object(
                    events_db,
                    "SessionLocal",
                    side_effect=fail_commit_session_factory,
                ),
                patch.object(events_db, "FALLBACK_LOG", str(fallback_path)),
                patch.object(
                    bandit,
                    "log_bandit_events",
                    side_effect=track_batch_result,
                ),
                patch.object(bandit, "_print_status"),
                patch.object(bandit.random, "random", return_value=0.99),
                patch("builtins.print", side_effect=OSError("output unavailable")),
            ):
                strategy = bandit.select_strategy()

            self.assertIn(strategy, bandit.DEFAULT_SCORES)
            self.assertEqual(batch_results, [False])
            self.assertEqual(len(sessions), 1)
            sessions[0].commit.assert_called_once()
            sessions[0].rollback.assert_called_once()
            sessions[0].close.assert_called_once()

            expected_events = [
                {
                    "action": "ucb",
                    "strategy": name,
                    "score": data["score"],
                    "uses": data["uses"],
                    "confidence_bonus": 999.0,
                    "drifted": False,
                    "recovery_time_seconds": None,
                    "service_name": None,
                }
                for name, data in bandit.DEFAULT_SCORES.items()
            ]
            expected_events.append({
                "action": "select",
                "strategy": "RESTART",
                "score": bandit.DEFAULT_SCORES["RESTART"]["score"],
                "uses": bandit.DEFAULT_SCORES["RESTART"]["uses"],
                "confidence_bonus": 999.0,
                "drifted": False,
                "recovery_time_seconds": None,
                "service_name": None,
            })
            self.assert_fallback_events(fallback_path, expected_events)

            verify_session = session_factory()
            try:
                self.assertEqual(
                    verify_session.query(events_db.BanditLog).count(),
                    0,
                )
            finally:
                verify_session.close()

    def test_update_score_keeps_score_when_persistence_fails(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            score_path = Path(temp_dir) / "scores.json"
            self.write_initial_scores(score_path)

            with (
                patch.object(bandit, "SCORES_FILE", str(score_path)),
                patch.object(
                    bandit,
                    "log_bandit_event",
                    return_value=False,
                ) as logger,
                patch("builtins.print"),
            ):
                result = bandit.update_score(
                    "STOP_START",
                    7.5,
                    True,
                    service_name="user_service",
                )

            self.assertAlmostEqual(result, 0.56)
            self.assert_updated_scores(score_path)
            self.assert_update_logged(logger)

    def test_unicode_output_failure_does_not_block_score_or_database_logging(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            score_path = Path(temp_dir) / "scores.json"
            strategy = "STOP_START\u2192"
            self.write_initial_scores(score_path, strategy)
            print_calls = []

            def fail_once_then_succeed(message):
                print_calls.append(message)
                if len(print_calls) == 1:
                    arrow_index = message.index("\u2192")
                    raise UnicodeEncodeError(
                        "cp1252",
                        message,
                        arrow_index,
                        arrow_index + 1,
                        "character maps to <undefined>",
                    )

            with (
                patch.object(bandit, "SCORES_FILE", str(score_path)),
                patch.object(
                    bandit,
                    "log_bandit_event",
                    return_value=True,
                ) as log_bandit_event,
                patch("builtins.print", side_effect=fail_once_then_succeed),
            ):
                result = bandit.update_score(
                    strategy,
                    7.5,
                    True,
                    service_name="user_service",
                )

            self.assertAlmostEqual(result, 0.56)
            self.assertEqual(len(print_calls), 2)
            self.assertFalse(print_calls[0].isascii())
            self.assertTrue(print_calls[1].isascii())
            self.assertIn(r"\u2192", print_calls[1])
            self.assert_updated_scores(score_path, strategy)
            self.assert_update_logged(log_bandit_event, strategy)

    def test_successful_update_keeps_existing_score_and_log_values(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            score_path = Path(temp_dir) / "scores.json"
            self.write_initial_scores(score_path)

            with (
                patch.object(bandit, "SCORES_FILE", str(score_path)),
                patch.object(
                    bandit,
                    "log_bandit_event",
                    return_value=True,
                ) as log_bandit_event,
                patch("builtins.print") as output,
            ):
                result = bandit.update_score(
                    "STOP_START",
                    7.5,
                    True,
                    service_name="user_service",
                )

            self.assertAlmostEqual(result, 0.56)
            output.assert_called_once_with(
                "[BANDIT] Score updated - STOP_START: 0.500 -> 0.560"
            )
            self.assert_updated_scores(score_path)
            self.assert_update_logged(log_bandit_event)


if __name__ == "__main__":
    unittest.main()
