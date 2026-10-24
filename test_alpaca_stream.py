import os
import asyncio
import logging

from dotenv import load_dotenv
from alpaca.data.live import StockDataStream
from alpaca.data.enums import DataFeed

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

load_dotenv(".env", override=True)

api_key = os.getenv("ALPACA_API_KEY")
api_secret = os.getenv("ALPACA_API_SECRET")

if not api_key or not api_secret:
    raise SystemExit("ERROR: Alpaca credentials missing from .env")


async def handle_trade(trade):
    print(
        f"TRADE RECEIVED: {trade.symbol} ${trade.price}",
        flush=True,
    )


async def main():
    stream = StockDataStream(
        api_key,
        api_secret,
        feed=DataFeed.IEX,
    )

    stream.subscribe_trades(handle_trade, "AAPL", "MSFT")

    print("Starting Alpaca WebSocket diagnostic...", flush=True)
    print("Waiting for connection logs. Press Ctrl+C to stop.", flush=True)

    await stream._run_forever()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nDiagnostic stopped.", flush=True)
    except Exception as exc:
        print(f"FATAL ERROR: {type(exc).__name__}: {exc}", flush=True)
