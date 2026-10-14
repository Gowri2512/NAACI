import os
import sys
import time
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv
from sqlalchemy import text

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
load_dotenv(os.path.join(ROOT, ".env"))
load_dotenv(os.path.join(ROOT, "database", ".env"))

from database.events_db import SessionLocal  # noqa: E402

SYMBOLS = ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "META", "NVDA", "NFLX", "AMD", "INTC"]
CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
HEADERS = {"User-Agent": "Mozilla/5.0"}
FAST_SECONDS = 15
SLOW_SECONDS = 300
ALWAYS_FAST = os.getenv("US_ALWAYS_FAST") == "1"


class RateLimited(Exception):
    pass


def log(message):
    print(f"[US-TICKS] {datetime.now().strftime('%H:%M:%S')} {message}", flush=True)


def us_window_open():
    """13:00-21:00 UTC on weekdays covers 9:30-16:00 New York time in both DST states."""
    now = datetime.now(timezone.utc)
    return now.weekday() < 5 and 13 <= now.hour < 21


def fetch_points(symbol):
    resp = requests.get(
        CHART_URL.format(ticker=symbol),
        params={"interval": "1m", "range": "1d"},
        headers=HEADERS,
        timeout=10,
    )
    if resp.status_code in (401, 403, 429):
        raise RateLimited(f"Yahoo returned HTTP {resp.status_code}")
    resp.raise_for_status()

    result = resp.json()["chart"]["result"][0]
    stamps = result.get("timestamp") or []
    quote = ((result.get("indicators") or {}).get("quote") or [{}])[0]
    closes = quote.get("close") or []
    return [
        (datetime.fromtimestamp(t, timezone.utc).replace(tzinfo=None), float(c))
        for t, c in zip(stamps, closes)
        if c is not None
    ]


def load_last_ticks():
    db = SessionLocal()
    try:
        rows = db.execute(text("SELECT symbol, max(ts) FROM price_ticks GROUP BY symbol")).fetchall()
        return {symbol: ts for symbol, ts in rows}
    finally:
        db.close()


def write_ticks(ticks):
    db = SessionLocal()
    try:
        for start in range(0, len(ticks), 300):
            chunk = ticks[start:start + 300]
            vals, params = [], {}
            for i, (symbol, price, ts) in enumerate(chunk):
                vals.append(f"(:s{i}, :p{i}, :t{i})")
                params[f"s{i}"] = symbol
                params[f"p{i}"] = price
                params[f"t{i}"] = ts
            db.execute(text("INSERT INTO price_ticks (symbol, price, ts) VALUES " + ", ".join(vals)), params)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main():
    log(f"Starting US ticks poller for {len(SYMBOLS)} stocks (Yahoo chart endpoint).")
    last_tick = load_last_ticks()

    while True:
        started = time.monotonic()
        ticks, newest, failures = [], {}, 0

        try:
            for symbol in SYMBOLS:
                try:
                    points = fetch_points(symbol)
                except RateLimited:
                    raise
                except Exception as exc:
                    failures += 1
                    log(f"{symbol}: fetch failed: {type(exc).__name__}: {exc}")
                    continue

                seen = last_tick.get(symbol)
                fresh = [(symbol, p, ts) for ts, p in points if seen is None or ts > seen]
                ticks.extend(fresh)
                if fresh:
                    newest[symbol] = fresh[-1][2]
                time.sleep(0.25)
        except RateLimited as exc:
            log(f"{exc}; backing off for 60s")
            time.sleep(60)
            continue

        if ticks:
            try:
                write_ticks(ticks)
            except Exception as exc:
                log(f"DB write failed: {type(exc).__name__}: {exc}")
            else:
                last_tick.update(newest)
                log(f"Cycle ok: {len(ticks)} new ticks, {failures} failed")
        else:
            log(f"Cycle ok: no new ticks, {failures} failed")

        interval = FAST_SECONDS if (ALWAYS_FAST or us_window_open()) else SLOW_SECONDS
        time.sleep(max(1, interval - (time.monotonic() - started)))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("Stopped.")