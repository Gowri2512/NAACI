import json
import os
import math
import random
import threading
from collections import deque
import sys
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from database.events_db import log_bandit_event, log_bandit_events

SCORES_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    '..', 'logs', 'strategy_scores.json'
)

DEFAULT_SCORES = {
    "RESTART":    {"score": 0.5, "uses": 0, "total_time": 0.0, "wins": 0, "history": []},
    "STOP_START": {"score": 0.5, "uses": 0, "total_time": 0.0, "wins": 0, "history": []},
    "RECREATE":   {"score": 0.5, "uses": 0, "total_time": 0.0, "wins": 0, "history": []},
}

EXPLORATION_CONSTANT = 0.4   # controls how strongly uncertainty drives exploration
HISTORY_WINDOW = 10          # how many recent outcomes count as "recent" for drift checks
DRIFT_THRESHOLD = 0.25       # how far recent vs long-term can diverge before we call it drift
MIN_EPSILON = 0.05          # small permanent exploration floor, never fully exploit-only
_scores_lock = threading.RLock()


def _print_status(message):
    try:
        print(message)
    except UnicodeEncodeError:
        ascii_message = message.encode("ascii", errors="backslashreplace").decode("ascii")
        print(ascii_message)


def load_scores():
    try:
        with open(SCORES_FILE, 'r') as f:
            scores = json.load(f)
    except FileNotFoundError:
        return {k: v.copy() for k, v in DEFAULT_SCORES.items()}

    # Backfill "history" for scores files saved before this upgrade
    for s in scores.values():
        if "history" not in s:
            s["history"] = []
    return scores


def save_scores(scores):
    os.makedirs(os.path.dirname(SCORES_FILE), exist_ok=True)
    with open(SCORES_FILE, 'w') as f:
        json.dump(scores, f, indent=2)


def _confidence_bonus(uses, total_trials):
    """
    UCB1-style bonus: large when a strategy has been tried rarely relative
    to the total, shrinks as more evidence accumulates. This is what lets
    the bandit say 'I'm not confident about this yet' instead of treating
    one bad early sample as the final word.
    """
    if uses == 0:
        return float("inf")  # force trying every strategy at least once
    return EXPLORATION_CONSTANT * math.sqrt(math.log(max(total_trials, 1)) / uses)


def _detect_drift(strategy_data):
    """
    Compares a strategy's recent performance against its long-term score.
    If they've diverged a lot, treat the long-term score as stale —
    Azure's real-world behavior for that strategy may have genuinely changed.
    Returns True if drift is detected.
    """
    history = strategy_data["history"]
    if len(history) < HISTORY_WINDOW:
        return False  # not enough recent data to judge drift yet

    recent = history[-HISTORY_WINDOW:]
    recent_avg = sum(recent) / len(recent)
    long_term = strategy_data["score"]

    return abs(recent_avg - long_term) > DRIFT_THRESHOLD


def select_strategy():
    with _scores_lock:
        return _select_strategy_locked()


def _select_strategy_locked():
    scores = load_scores()
    total_trials = sum(s["uses"] for s in scores.values()) or 1

    # Compute every strategy's confidence bonus up front and log all of them,
    # so rarely-picked strategies still get a confidence record on each decision
    bonuses = {name: _confidence_bonus(data["uses"], total_trials)
               for name, data in scores.items()}
    events = []
    for name, data in scores.items():
        b = bonuses[name]
        events.append({
            "action": "ucb",
            "strategy": name,
            "score": data["score"],
            "uses": data["uses"],
            "confidence_bonus": b if b != float("inf") else 999.0,
        })

    if random.random() < MIN_EPSILON:
        chosen = random.choice(list(scores.keys()))
        _print_status(f"[BANDIT] Random exploration floor - trying {chosen}")
        selection_event = {
            "action": "select",
            "strategy": chosen,
            "score": scores[chosen]["score"],
            "uses": scores[chosen]["uses"],
        }
    else:
        ucb_values = {
            name: data["score"] + bonuses[name]
            for name, data in scores.items()
        }
        chosen = max(ucb_values, key=ucb_values.get)
        bonus_used = bonuses[chosen]
        _print_status(f"[BANDIT] Selecting {chosen} "
                      f"(score: {scores[chosen]['score']:.3f}, confidence bonus: {bonus_used:.3f})")
        selection_event = {
            "action": "select",
            "strategy": chosen,
            "score": scores[chosen]["score"],
            "uses": scores[chosen]["uses"],
            "confidence_bonus": (
                bonus_used if bonus_used != float("inf") else 999.0
            ),
        }

    events.append(selection_event)
    log_bandit_events(events)
    return chosen


def update_score(strategy, recovery_time, success, service_name="unknown"):
    with _scores_lock:
        return _update_score_locked(
            strategy,
            recovery_time,
            success,
            service_name,
        )


def _update_score_locked(strategy, recovery_time, success, service_name):
    scores = load_scores()
    if strategy not in scores:
        scores[strategy] = {"score": 0.5, "uses": 0, "total_time": 0.0, "wins": 0, "history": []}

    if success:
        if recovery_time < 5:    outcome = 1.0
        elif recovery_time < 10: outcome = 0.7
        elif recovery_time < 20: outcome = 0.4
        else:                     outcome = 0.2
    else:
        outcome = 0.0

    old_score = scores[strategy]["score"]
    new_score = old_score * 0.7 + outcome * 0.3

    scores[strategy]["score"] = round(new_score, 4)
    scores[strategy]["uses"] += 1
    scores[strategy]["total_time"] += recovery_time
    if success:
        scores[strategy]["wins"] += 1

    scores[strategy]["history"].append(outcome)
    scores[strategy]["history"] = scores[strategy]["history"][-HISTORY_WINDOW * 2:]  # cap stored history

    drifted = _detect_drift(scores[strategy])
    if drifted:
        # Treat accumulated confidence as partially stale: halve "uses"
        # so the UCB confidence bonus grows again, pushing the bandit to
        # re-explore this strategy rather than trusting an outdated score.
        scores[strategy]["uses"] = max(1, scores[strategy]["uses"] // 2)
        _print_status(f"[BANDIT] Drift detected for {strategy} - recent performance diverges "
                      f"from long-term score, increasing exploration priority")

    save_scores(scores)
    log_bandit_event("update", strategy, new_score, scores[strategy]["uses"],
                      drifted=drifted, recovery_time_seconds=recovery_time,
                      service_name=service_name)
    _print_status(f"[BANDIT] Score updated - {strategy}: {old_score:.3f} -> {new_score:.3f}"
                  + (" [DRIFT]" if drifted else ""))
    return new_score


def get_all_scores():
    with _scores_lock:
        return load_scores()


def get_best_strategy():
    with _scores_lock:
        scores = load_scores()
        return max(scores, key=lambda s: scores[s]["score"])