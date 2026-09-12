import json
import os
import random
from datetime import datetime

SCORES_FILE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    '..', '..', 'logs', 'strategy_scores.json'
)

DEFAULT_SCORES = {
    "RESTART":    {"score": 0.5, "uses": 0, "total_time": 0.0, "wins": 0},
    "STOP_START": {"score": 0.5, "uses": 0, "total_time": 0.0, "wins": 0},
    "RECREATE":   {"score": 0.5, "uses": 0, "total_time": 0.0, "wins": 0},
}

EPSILON = 0.2

def load_scores():
    try:
        with open(SCORES_FILE, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        return DEFAULT_SCORES.copy()

def save_scores(scores):
    os.makedirs(os.path.dirname(SCORES_FILE), exist_ok=True)
    with open(SCORES_FILE, 'w') as f:
        json.dump(scores, f, indent=2)

def select_strategy():
    scores = load_scores()
    if random.random() < EPSILON:
        chosen = random.choice(list(scores.keys()))
        print(f"[BANDIT] Exploring — trying {chosen}")
        return chosen
    best = max(scores, key=lambda s: scores[s]["score"])
    print(f"[BANDIT] Exploiting — selecting {best} (score: {scores[best]['score']:.3f})")
    return best

def update_score(strategy, recovery_time, success, service_name="unknown"):
    scores = load_scores()
    if strategy not in scores:
        scores[strategy] = {"score": 0.5, "uses": 0, "total_time": 0.0, "wins": 0}

    if success:
        if recovery_time < 5:   outcome = 1.0
        elif recovery_time < 10: outcome = 0.7
        elif recovery_time < 20: outcome = 0.4
        else:                    outcome = 0.2
    else:
        outcome = 0.0

    old_score = scores[strategy]["score"]
    new_score = old_score * 0.7 + outcome * 0.3

    scores[strategy]["score"] = round(new_score, 4)
    scores[strategy]["uses"] += 1
    scores[strategy]["total_time"] += recovery_time
    if success:
        scores[strategy]["wins"] += 1

    save_scores(scores)
    print(f"[BANDIT] Score updated — {strategy}: {old_score:.3f} → {new_score:.3f}")
    return new_score

def get_all_scores():
    return load_scores()

def get_best_strategy():
    scores = load_scores()
    return max(scores, key=lambda s: scores[s]["score"])