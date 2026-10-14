import os
import sys
import time
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv
from sqlalchemy import text

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
load_dotenv(os.path.join(ROOT, ".env"))
load_dotenv(os.path.join(ROOT, "database", ".env"))

from database.events_db import SessionLocal  # noqa: E402

# NSE symbol -> (Yahoo ticker, company name)
SYMBOLS = {
    "RELIANCE":   ("RELIANCE.NS",   "Reliance Industries Ltd."),
    "TCS":        ("TCS.NS",        "Tata Consultancy Services Ltd."),
    "HDFCBANK":   ("HDFCBANK.NS",   "HDFC Bank Ltd."),
    "INFY":       ("INFY.NS",       "Infosys Ltd."),
    "ICICIBANK":  ("ICICIBANK.NS",  "ICICI Bank Ltd."),
    "SBIN":       ("SBIN.NS",       "State Bank of India"),
    "BHARTIARTL": ("BHARTIARTL.NS", "Bharti Airtel Ltd."),
    "ITC":        ("ITC.NS",        "ITC Ltd."),
    "LT":         ("LT.NS",         "Larsen & Toubro Ltd."),
    "HINDUNILVR": ("HINDUNILVR.NS", "Hindustan Unilever Ltd."),
}

CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
HEADERS = {"User-Agent": "Mozilla/5.0"}
FAST_SECONDS = 15      # while NSE is open
SLOW_SECONDS = 300     # while closed
ALWAYS_FAST = os.getenv("IN_ALWAYS_FAST") == "1"
IST = timezone(timedelta(hours=5, minutes=30))


class RateLimited(Exception):
    pass


def log(message):
    print(f"[IN-POLLER] {datetime.now().strftime('%H:%M:%S')} {message}", flush=True)


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def nse_window_open():
    """Mon-Fri, 9:15 to 15:30 IST; exchange holidays are not handled."""
    ist = datetime.now(timezone.utc).astimezone(IST)

    if ist.weekday() >= 5:
        return False

    minutes = ist.hour * 60 + ist.minute
    return 9 * 60 + 15 <= minutes < 15 * 60 + 30


def fetch(symbol):
    ticker, _ = SYMBOLS[symbol]
    resp = requests.get(
        CHART_URL.format(ticker=ticker),
        params={"interval": "1m", "range": "1d"},
        headers=HEADERS,
        timeout=10,
    )
    if resp.status_code in (401, 403, 429):
        raise RateLimited(f"Yahoo returned HTTP {resp.status_code}")
    resp.raise_for_status()

    result = resp.json()["chart"]["result"][0]
    meta = result["meta"]
    stamps = result.get("timestamp") or []
    quote = ((result.get("indicators") or {}).get("quote") or [{}])[0]
    closes = quote.get("close") or []

    points = [
        (datetime.fromtimestamp(t, timezone.utc).replace(tzinfo=None), float(c))
        for t, c in zip(stamps, closes)
        if c is not None
    ]
    return {
        "price": meta.get("regularMarketPrice"),
        "prev_close": meta.get("chartPreviousClose") or meta.get("previousClose"),
        "market_time": meta.get("regularMarketTime"),
        "points": points,
    }


def write_all(quotes, ticks):
    """One transaction: upsert the latest quotes, then append new ticks."""
    db = SessionLocal()
    try:
        if quotes:
            rows, params = [], {}
            for i, q in enumerate(quotes):
                rows.append(f"(:s{i}, :n{i}, :p{i}, :c{i}, :pct{i}, NULL, :u{i})")
                params[f"s{i}"] = q["symbol"]
                params[f"n{i}"] = q["name"]
                params[f"p{i}"] = q["price"]
                params[f"c{i}"] = q["change"]
                params[f"pct{i}"] = q["pct"]
                params[f"u{i}"] = q["updated"]
            db.execute(text(
                "INSERT INTO stock_cache (symbol, company_name, current_price, "
                "price_change, price_change_percent, volume, last_updated) VALUES "
                + ", ".join(rows)
                + " ON CONFLICT (symbol) DO UPDATE SET "
                "company_name = EXCLUDED.company_name, "
                "current_price = EXCLUDED.current_price, "
                "price_change = EXCLUDED.price_change, "
                "price_change_percent = EXCLUDED.price_change_percent, "
                "volume = EXCLUDED.volume, "
                "last_updated = EXCLUDED.last_updated"
            ), params)

        for start in range(0, len(ticks), 300):
            chunk = ticks[start:start + 300]
            vals, params = [], {}
            for i, (symbol, price, ts) in enumerate(chunk):
                vals.append(f"(:s{i}, :p{i}, :t{i})")
                params[f"s{i}"] = symbol
                params[f"p{i}"] = price
                params[f"t{i}"] = ts
            db.execute(text(
                "INSERT INTO price_ticks (symbol, price, ts) VALUES " + ", ".join(vals)
            ), params)

        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def load_last_ticks():
    db = SessionLocal()
    try:
        rows = db.execute(text("SELECT symbol, max(ts) FROM price_ticks GROUP BY symbol")).fetchall()
        return {symbol: ts for symbol, ts in rows}
    finally:
        db.close()


def main():
    log(f"Starting NSE poller for {len(SYMBOLS)} stocks (Yahoo chart endpoint).")
    last_tick = load_last_ticks()

    while True:
        started = time.monotonic()
        quotes, ticks, failures = [], [], 0
        newest = {}

        try:
            for symbol, (_, name) in SYMBOLS.items():
                try:
                    data = fetch(symbol)
                except RateLimited:
                    raise
                except Exception as exc:
                    failures += 1
                    log(f"{symbol}: fetch failed: {type(exc).__name__}: {exc}")
                    continue

                price = data["price"]
                if price is None or float(price) <= 0:
                    failures += 1
                    log(f"{symbol}: no price in response")
                    continue

                price = float(price)
                prev = data["prev_close"]
                change = price - float(prev) if prev else 0.0
                pct = (change / float(prev)) * 100 if prev else 0.0

                
                # Timestamp when this quote was successfully fetched for the cache.
                updated = utc_now()


                quotes.append({
                    "symbol": symbol, "name": name, "price": price,
                    "change": change, "pct": pct, "updated": updated,
                })

                seen = last_tick.get(symbol)
                fresh = [(symbol, p, ts) for ts, p in data["points"] if seen is None or ts > seen]
                ticks.extend(fresh)
                if fresh:
                    newest[symbol] = fresh[-1][2]

                time.sleep(0.25)
        except RateLimited as exc:
            log(f"{exc}; backing off for 60s")
            time.sleep(60)
            continue

        if quotes:
            t0 = time.monotonic()
            try:
                write_all(quotes, ticks)
            except Exception as exc:
                log(f"DB write failed: {type(exc).__name__}: {exc}")
            else:
                last_tick.update(newest)
                log(f"Cycle ok: {len(quotes)} symbols, {len(ticks)} new ticks, "
                    f"{failures} failed, write {time.monotonic() - t0:.2f}s")
        else:
            log("Cycle produced no quotes")

        interval = FAST_SECONDS if (ALWAYS_FAST or nse_window_open()) else SLOW_SECONDS
        time.sleep(max(1, interval - (time.monotonic() - started)))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("Stopped.")