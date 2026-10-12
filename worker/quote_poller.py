import logging
import os
import signal
import sys
import threading
import time
from datetime import datetime, timezone

import requests
from alpaca.data.enums import DataFeed
from alpaca.data.live import StockDataStream
from dotenv import load_dotenv
from sqlalchemy import text

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

# Load project configuration.
load_dotenv(os.path.join(ROOT, ".env"))
load_dotenv(os.path.join(ROOT, "database", ".env"))

from database.events_db import SessionLocal  # noqa: E402

ALPACA_API_KEY = os.getenv("ALPACA_API_KEY")
ALPACA_API_SECRET = os.getenv("ALPACA_API_SECRET")

SNAPSHOT_URL = "https://data.alpaca.markets/v2/stocks/snapshots"

FLUSH_SECONDS = 3            # how often pending prices are written to Neon
HEARTBEAT_SECONDS = 30       # how often a "still alive" line is printed
RECONNECT_DELAY_SECONDS = 10

COMPANIES = {
    "AAPL": "Apple Inc.",
    "GOOGL": "Alphabet Inc.",
    "MSFT": "Microsoft Corporation",
    "AMZN": "Amazon.com Inc.",
    "TSLA": "Tesla Inc.",
    "META": "Meta Platforms Inc.",
    "NVDA": "NVIDIA Corporation",
    "NFLX": "Netflix Inc.",
    "AMD": "Advanced Micro Devices Inc.",
    "INTC": "Intel Corporation",
}

# Previous daily closes are used to calculate daily price changes.
PREVIOUS_CLOSES = {}

# Latest price per symbol waiting to be written: {symbol: (price, time)}
PENDING = {}
PENDING_LOCK = threading.Lock()
STATS = {"trades": 0}
STOP = threading.Event()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


def log(message):
    print(
        f"[POLLER] {datetime.now().strftime('%H:%M:%S')} {message}",
        flush=True,
    )


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def write_items(items):
    """Write many quotes to stock_cache in ONE statement (one round trip).

    items is {symbol: (price, time)}. Volume is stored as NULL on purpose:
    IEX-only volume is a small fraction of real market volume.
    """
    if not items:
        return

    value_rows = []
    params = {}
    for i, (symbol, (price, when)) in enumerate(items.items()):
        previous_close = PREVIOUS_CLOSES.get(symbol)
        if previous_close and previous_close > 0:
            change = price - previous_close
            pct = (change / previous_close) * 100
        else:
            # Do not invent a daily change if the baseline is unavailable.
            change = 0.0
            pct = 0.0

        value_rows.append(
            f"(:s{i}, :n{i}, :p{i}, :c{i}, :pct{i}, NULL, :u{i})"
        )
        params[f"s{i}"] = symbol
        params[f"n{i}"] = COMPANIES[symbol]
        params[f"p{i}"] = price
        params[f"c{i}"] = change
        params[f"pct{i}"] = pct
        params[f"u{i}"] = when

    statement = text(
        "INSERT INTO stock_cache "
        "(symbol, company_name, current_price, price_change, "
        "price_change_percent, volume, last_updated) VALUES "
        + ", ".join(value_rows)
        + " ON CONFLICT (symbol) DO UPDATE SET "
        "company_name = EXCLUDED.company_name, "
        "current_price = EXCLUDED.current_price, "
        "price_change = EXCLUDED.price_change, "
        "price_change_percent = EXCLUDED.price_change_percent, "
        "volume = EXCLUDED.volume, "
        "last_updated = EXCLUDED.last_updated"
    )

    db = SessionLocal()
    try:
        db.execute(statement, params)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def flush_pending():
    """Write the latest pending price of every changed symbol to Neon."""
    with PENDING_LOCK:
        items = dict(PENDING)
        PENDING.clear()

    if not items:
        return

    started = time.monotonic()
    try:
        write_items(items)
    except Exception as exc:
        # Put the prices back, unless a newer price has already arrived.
        with PENDING_LOCK:
            for symbol, value in items.items():
                PENDING.setdefault(symbol, value)
        log(f"Flush failed: {type(exc).__name__}: {exc}")
        return

    elapsed = time.monotonic() - started
    log(f"Flushed {len(items)} symbols to Neon in {elapsed:.2f}s")


def flusher_loop():
    """Background thread: flush every few seconds, print a heartbeat."""
    last_heartbeat = time.monotonic()
    while True:
        time.sleep(FLUSH_SECONDS)
        try:
            flush_pending()
        except Exception as exc:
            log(f"Flusher error: {type(exc).__name__}: {exc}")

        now = time.monotonic()
        if now - last_heartbeat >= HEARTBEAT_SECONDS:
            with PENDING_LOCK:
                received = STATS["trades"]
                STATS["trades"] = 0
            log(
                f"Heartbeat: {received} trades received in the last "
                f"{int(now - last_heartbeat)}s"
            )
            last_heartbeat = now


def initialize_snapshots():
    """Seed the cache and daily-close baselines with one batch request."""
    headers = {
        "APCA-API-KEY-ID": ALPACA_API_KEY,
        "APCA-API-SECRET-KEY": ALPACA_API_SECRET,
    }
    params = {
        "symbols": ",".join(COMPANIES.keys()),
        "feed": "iex",
    }

    log("Requesting initial snapshots for all 10 stocks...")

    response = requests.get(
        SNAPSHOT_URL,
        headers=headers,
        params=params,
        timeout=20,
    )

    log(f"Snapshot HTTP status: {response.status_code}")

    if response.status_code == 401:
        raise RuntimeError(
            "Alpaca rejected the credentials. Check the API key pair in .env."
        )

    if response.status_code == 403:
        raise RuntimeError(
            "Alpaca denied access to the requested market-data feed."
        )

    response.raise_for_status()
    snapshots = response.json()

    items = {}
    now = utc_now()

    for symbol in COMPANIES:
        snapshot = snapshots.get(symbol, {})

        previous_bar = snapshot.get("prevDailyBar") or {}
        daily_bar = snapshot.get("dailyBar") or {}
        latest_trade = snapshot.get("latestTrade") or {}

        previous_close = previous_bar.get("c")
        latest_price = latest_trade.get("p") or daily_bar.get("c")

        if previous_close is not None:
            PREVIOUS_CLOSES[symbol] = float(previous_close)

        if latest_price is not None and float(latest_price) > 0:
            items[symbol] = (float(latest_price), now)
            log(f"{symbol}: initial price ${float(latest_price):.2f}")
        else:
            log(f"{symbol}: no snapshot price; waiting for a trade")

    started = time.monotonic()
    write_items(items)
    log(
        f"Initial snapshot saved: {len(items)} symbols in "
        f"{time.monotonic() - started:.2f}s"
    )


async def handle_trade(trade):
    """Called for every trade. Does NO database work, only remembers it."""
    symbol = trade.symbol
    if symbol not in COMPANIES:
        return

    try:
        price = float(trade.price)
    except (TypeError, ValueError):
        return

    if price <= 0:
        return

    with PENDING_LOCK:
        PENDING[symbol] = (price, utc_now())
        STATS["trades"] += 1


def build_stream():
    stream = StockDataStream(
        ALPACA_API_KEY,
        ALPACA_API_SECRET,
        feed=DataFeed.IEX,
    )
    stream.subscribe_trades(handle_trade, *COMPANIES.keys())
    return stream


def _request_stop(signum, frame):
    STOP.set()
    raise KeyboardInterrupt


def main():
    if not ALPACA_API_KEY or not ALPACA_API_SECRET:
        log(
            "Missing credentials. Add ALPACA_API_KEY and "
            "ALPACA_API_SECRET to the project-root .env file."
        )
        sys.exit(1)

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, _request_stop)

    log(f"Starting Alpaca IEX stream for {len(COMPANIES)} stocks.")

    try:
        initialize_snapshots()
    except Exception as exc:
        log(f"FATAL ERROR during startup: {type(exc).__name__}: {exc}")
        sys.exit(1)

    threading.Thread(target=flusher_loop, daemon=True).start()

    try:
        while not STOP.is_set():
            stream = build_stream()
            log("Subscribed to trades for: " + ", ".join(COMPANIES.keys()))
            log("Starting WebSocket connection now...")

            try:
                stream.run()
                if not STOP.is_set():
                    log("WebSocket stream stopped; will reconnect.")
            except KeyboardInterrupt:
                raise
            except Exception as exc:
                log(f"WebSocket error: {type(exc).__name__}: {exc}")

            if STOP.wait(RECONNECT_DELAY_SECONDS):
                break

            try:
                initialize_snapshots()
            except Exception as exc:
                log(f"Snapshot refresh failed: {type(exc).__name__}: {exc}")
    except KeyboardInterrupt:
        pass

    log("Shutdown requested; flushing last prices.")
    try:
        flush_pending()
    except Exception as exc:
        log(f"Final flush failed: {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()