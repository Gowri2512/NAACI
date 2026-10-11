from sqlalchemy import func
from collections import Counter
from events_db import SessionLocal, HealingEvent, BanditLog


def shorten(detail):
    if not detail:
        return "unknown"
    if "status=503" in detail:
        return "status=503 (service unavailable)"
    if "SSLError" in detail:
        return "SSL connection error"
    if "Read timed out" in detail:
        return "read timeout"
    if "exit status 1" in detail:
        return "az CLI exit status 1"
    return detail[:60]


def print_strategy_summary():
    db = SessionLocal()
    try:
        print("\n=== Strategy Performance (heal_success events only) ===\n")
        results = (
            db.query(
                HealingEvent.strategy,
                func.count(HealingEvent.id).label("count"),
                func.avg(HealingEvent.recovery_time_seconds).label("avg_time"),
                func.min(HealingEvent.recovery_time_seconds).label("min_time"),
                func.max(HealingEvent.recovery_time_seconds).label("max_time"),
            )
            .filter(HealingEvent.event_type == "heal_success")
            .group_by(HealingEvent.strategy)
            .order_by(func.avg(HealingEvent.recovery_time_seconds))
            .all()
        )

        print(f"{'Strategy':<12} {'Count':<8} {'Avg (s)':<10} {'Min (s)':<10} {'Max (s)':<10}")
        print("-" * 52)
        for row in results:
            print(f"{row.strategy:<12} {row.count:<8} {float(row.avg_time):<10.2f} {float(row.min_time):<10.2f} {float(row.max_time):<10.2f}")

        print("\n=== Per-service breakdown ===\n")
        service_results = (
            db.query(
                HealingEvent.service_name,
                HealingEvent.strategy,
                func.count(HealingEvent.id).label("count"),
                func.avg(HealingEvent.recovery_time_seconds).label("avg_time"),
            )
            .filter(HealingEvent.event_type == "heal_success")
            .group_by(HealingEvent.service_name, HealingEvent.strategy)
            .order_by(HealingEvent.service_name, HealingEvent.strategy)
            .all()
        )

        print(f"{'Service':<15} {'Strategy':<12} {'Count':<8} {'Avg (s)':<10}")
        print("-" * 45)
        for row in service_results:
            print(f"{row.service_name:<15} {row.strategy:<12} {row.count:<8} {float(row.avg_time):<10.2f}")

        print("\n=== Potential outliers (>120s, possibly sleep/wake artifacts) ===\n")
        outliers = (
            db.query(HealingEvent)
            .filter(HealingEvent.event_type == "heal_success")
            .filter(HealingEvent.recovery_time_seconds > 120)
            .all()
        )
        if outliers:
            for o in outliers:
                print(f"  [{o.timestamp}] {o.service_name} {o.strategy}: {o.recovery_time_seconds}s")
        else:
            print("  None found.")

        print("\n=== Failures (grouped) ===\n")
        failures = (
            db.query(HealingEvent)
            .filter(HealingEvent.event_type.in_(["heal_failed", "crash_failed"]))
            .all()
        )
        total_count = db.query(func.count(HealingEvent.id)).scalar()
        chaos_misses = (
            db.query(func.count(HealingEvent.id))
            .filter(HealingEvent.event_type == "crash_missed")
            .scalar()
        )
        chaos_indeterminate = (
            db.query(func.count(HealingEvent.id))
            .filter(HealingEvent.event_type == "crash_indeterminate")
            .scalar()
        )
        print(f"Total events logged: {total_count}")
        print(f"Failed events: {len(failures)}")
        print(f"Chaos injection misses (not counted as failures): {chaos_misses}")
        print(f"Chaos injection outcomes unknown: {chaos_indeterminate}")

        grouped = Counter((f.event_type, shorten(f.detail)) for f in failures)
        for (etype, reason), count in grouped.most_common():
            print(f"  {count:>4}x  {etype:<14} {reason}")

        print("\n=== Bandit Confidence & Drift (Phase 3) ===\n")
        drift_count = (
            db.query(func.count(BanditLog.id))
            .filter(BanditLog.drifted == True)
            .scalar()
        )
        print(f"Drift events detected: {drift_count}")

        ucb_rows = (
            db.query(
                BanditLog.strategy,
                func.count(BanditLog.id).label("snapshots"),
                func.min(BanditLog.confidence_bonus).label("min_bonus"),
                func.max(BanditLog.confidence_bonus).label("max_bonus"),
            )
            .filter(BanditLog.action == "ucb")
            .filter(BanditLog.confidence_bonus < 999)  # skip the "never tried" placeholder
            .group_by(BanditLog.strategy)
            .all()
        )
        picks = dict(
            db.query(BanditLog.strategy, func.count(BanditLog.id))
            .filter(BanditLog.action == "select")
            .group_by(BanditLog.strategy)
            .all()
        )
        print(f"\n{'Strategy':<12} {'Picked':<8} {'Snapshots':<10} {'Min bonus':<10} {'Max bonus':<10}")
        print("-" * 54)
        for row in ucb_rows:
            print(f"{row.strategy:<12} {picks.get(row.strategy, 0):<8} {row.snapshots:<10} "
                  f"{float(row.min_bonus):<10.3f} {float(row.max_bonus):<10.3f}")
    finally:
        db.close()

if __name__ == "__main__":
    print_strategy_summary()