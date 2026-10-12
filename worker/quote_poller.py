import os
import sys
from datetime import datetime, timezone
import logging
from alpaca.data.live import StockDataStream
import requests
from dotenv import load_dotenv
from sqlalchemy import text
from alpaca.data.live import StockDataStream
from alpaca.data.enums import DataFeed

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

# Load project configuration.
load_dotenv(os.path.join(ROOT, ".env"))
load_dotenv(os.path.join(ROOT, "database", ".env"))

from database.events_db import SessionLocal  # noqa: E402

ALPACA_API_KEY = os.getenv("ALPACA_API_KEY")
ALPACA_API_SECRET = os.getenv("ALPACA_API_SECRET")

SNAPSHOT_URL = "https://data.alpaca.markets/v2/stocks/snapshots"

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

UPSERT = text("""
    INSERT INTO stock_cache
        (symbol, company_name, current_price, price_change,
         price_change_percent, volume, last_updated)
    VALUES
        (:symbol, :name, :price, :change, :pct, :volume, :updated)
    ON CONFLICT (symbol) DO UPDATE SET
        company_name = EXCLUDED.company_name,
        current_price = EXCLUDED.current_price,
        price_change = EXCLUDED.price_change,
        price_change_percent = EXCLUDED.price_change_percent,
        volume = COALESCE(EXCLUDED.volume, stock_cache.volume),
        last_updated = EXCLUDED.last_updated
""")


def log(message):
    print(
        f"[POLLER] {datetime.now().strftime('%H:%M:%S')} {message}",
        flush=True,
    )


def save_quote(symbol, price, volume=None):
    """Save a stock price to the existing stock_cache table."""
    if symbol not in COMPANIES or price is None:
        return

    price = float(price)
    if price <= 0:
        return

    previous_close = PREVIOUS_CLOSES.get(symbol)

    if previous_close and previous_close > 0:
        change = price - previous_close
        pct = (change / previous_close) * 100
    else:
        # Do not invent a daily change if the baseline is unavailable.
        change = 0.0
        pct = 0.0

    db = SessionLocal()
    try:
        db.execute(
            UPSERT,
            {
                "symbol": symbol,
                "name": COMPANIES[symbol],
                "price": price,
                "change": change,
                "pct": pct,
                "volume": volume,
                "updated": datetime.now(timezone.utc).replace(tzinfo=None),
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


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

    for symbol in COMPANIES:
        snapshot = snapshots.get(symbol, {})

        previous_bar = snapshot.get("prevDailyBar") or {}
        daily_bar = snapshot.get("dailyBar") or {}
        latest_trade = snapshot.get("latestTrade") or {}

        previous_close = previous_bar.get("c")
        latest_price = latest_trade.get("p") or daily_bar.get("c")
        volume = daily_bar.get("v")

        if previous_close is not None:
            PREVIOUS_CLOSES[symbol] = float(previous_close)

        if latest_price is not None:
            save_quote(symbol, latest_price, volume)
            log(f"{symbol}: initial price ${float(latest_price):.2f}")
        else:
            log(f"{symbol}: no snapshot price; waiting for a trade")

    log("Initial snapshot processing finished.")


async def handle_trade(trade):
    """Process each new trade delivered by Alpaca's WebSocket."""
    symbol = trade.symbol

    try:
        save_quote(symbol, trade.price)
        log(f"{symbol}: trade ${float(trade.price):.2f} saved to database")
    except Exception as exc:
        log(f"{symbol}: database update failed: {type(exc).__name__}: {exc}")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

def main():
    if not ALPACA_API_KEY or not ALPACA_API_SECRET:
        log(
            "Missing credentials. Add ALPACA_API_KEY and "
            "ALPACA_API_SECRET to the project-root .env file."
        )
        sys.exit(1)

    log(f"Starting Alpaca IEX stream for {len(COMPANIES)} stocks.")

    try:
        initialize_snapshots()

        stream = StockDataStream(
            ALPACA_API_KEY,
            ALPACA_API_SECRET,
            feed=DataFeed.IEX,
        )

        stream.subscribe_trades(handle_trade, *COMPANIES.keys())

        log("Subscribed to trades for: " + ", ".join(COMPANIES.keys()))
        log("Starting WebSocket connection now...")

        try:
            stream.run()
        finally:
            log("WebSocket stream stopped.")


    except KeyboardInterrupt:
        log("Shutdown requested.")
    except Exception as exc:
        log(f"FATAL ERROR: {type(exc).__name__}: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
