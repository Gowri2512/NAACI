from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from pydantic import BaseModel
from datetime import datetime, timedelta
import httpx
import uvicorn
import os
import os
from dotenv import load_dotenv
from database import get_db, engine
from sqlalchemy import func
from models import Base, StockCache, Order, HealingEvent, BanditLog, HealthCheck

load_dotenv()

Base.metadata.create_all(bind=engine)

app = FastAPI(title="NAACI Markets — Data Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

ALPHA_VANTAGE_KEY = os.getenv("ALPHA_VANTAGE_KEY")
ALPHA_VANTAGE_URL = "https://www.alphavantage.co/query"

# Popular stocks available in the app
AVAILABLE_STOCKS = [
    "AAPL", "GOOGL", "MSFT", "AMZN", "TSLA",
    "META", "NVDA", "NFLX", "AMD", "INTC"
]

# ─── Request Models ────────────────────────────────────────────────────────────

class OrderRequest(BaseModel):
    user_id: int
    stock_symbol: str
    quantity: int
    price_at_purchase: float
    order_type: str

# ─── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "data_service",
        "version": "2.0-real"
    }

# ─── Stock List ────────────────────────────────────────────────────────────────

@app.get("/data/stocks")
def get_available_stocks():
    """Returns list of stocks available in the app"""
    return {"stocks": AVAILABLE_STOCKS}

# ─── Stock Price ───────────────────────────────────────────────────────────────

@app.get("/data/stocks/{symbol}")
def get_stock_price(symbol: str, db: Session = Depends(get_db)):
    symbol = symbol.upper()

    cached = db.query(StockCache).filter(StockCache.symbol == symbol).first()

    if cached:
        cache_age = datetime.utcnow() - cached.last_updated.replace(tzinfo=None)
        if cache_age < timedelta(minutes=5):
            return {
                "symbol": cached.symbol,
                "company_name": cached.company_name,
                "current_price": cached.current_price,
                "price_change": cached.price_change,
                "price_change_percent": cached.price_change_percent,
                "volume": cached.volume,
                "cached": True,
                "stale": False,
                "last_updated": cached.last_updated
            }

    # Cache missing or old: try a fresh fetch, but fall back gracefully on any failure
    try:
        response = httpx.get(ALPHA_VANTAGE_URL, params={
            "function": "GLOBAL_QUOTE",
            "symbol": symbol,
            "apikey": ALPHA_VANTAGE_KEY
        }, timeout=5)

        data = response.json()
        quote = data.get("Global Quote", {})

        # Alpha Vantage signals rate limiting with a "Note" or "Information" key, not an HTTP error
        if not quote or "Note" in data or "Information" in data:
            raise ValueError("Alpha Vantage rate-limited or returned no data")

        current_price = float(quote.get("05. price", 0))
        price_change = float(quote.get("09. change", 0))
        change_percent = quote.get("10. change percent", "0%").replace("%", "")
        volume = quote.get("06. volume", "0")

        if cached:
            cached.current_price = current_price
            cached.price_change = price_change
            cached.price_change_percent = float(change_percent)
            cached.volume = volume
            cached.last_updated = datetime.utcnow()
        else:
            cached = StockCache(
                symbol=symbol,
                company_name=symbol,
                current_price=current_price,
                price_change=price_change,
                price_change_percent=float(change_percent),
                volume=volume,
                last_updated=datetime.utcnow()
            )
            db.add(cached)
        db.commit()

        return {
            "symbol": symbol,
            "current_price": current_price,
            "price_change": price_change,
            "price_change_percent": float(change_percent),
            "volume": volume,
            "cached": False,
            "stale": False,
            "last_updated": datetime.utcnow()
        }

    except (httpx.TimeoutException, httpx.RequestError, ValueError):
        # External API failed or rate-limited: serve the old cached price instead of an error
        if cached:
            return {
                "symbol": cached.symbol,
                "company_name": cached.company_name,
                "current_price": cached.current_price,
                "price_change": cached.price_change,
                "price_change_percent": cached.price_change_percent,
                "volume": cached.volume,
                "cached": True,
                "stale": True,
                "last_updated": cached.last_updated
            }
        raise HTTPException(status_code=503, detail=f"Price data for {symbol} temporarily unavailable")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ─── Stock History ─────────────────────────────────────────────────────────────

@app.get("/data/stocks/{symbol}/history")
def get_stock_history(symbol: str):
    """
    Gets last 30 days of price history for charts.
    Uses Alpha Vantage TIME_SERIES_DAILY endpoint.
    """
    symbol = symbol.upper()

    try:
        response = httpx.get(ALPHA_VANTAGE_URL, params={
            "function": "TIME_SERIES_DAILY",
            "symbol": symbol,
            "outputsize": "compact",
            "apikey": ALPHA_VANTAGE_KEY
        }, timeout=15)

        data = response.json()
        time_series = data.get("Time Series (Daily)", {})

        if not time_series:
            raise HTTPException(
                status_code=404,
                detail=f"History for {symbol} not found or API limit reached"
            )

        # Get last 30 days
        history = []
        for date, values in list(time_series.items())[:30]:
            history.append({
                "date": date,
                "open": float(values["1. open"]),
                "high": float(values["2. high"]),
                "low": float(values["3. low"]),
                "close": float(values["4. close"]),
                "volume": values["5. volume"]
            })

        return {
            "symbol": symbol,
            "history": history
        }

    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Stock API timeout")

# ─── Orders ────────────────────────────────────────────────────────────────────

@app.post("/data/orders")
def place_order(request: OrderRequest, db: Session = Depends(get_db)):
    """Records a stock order (buy or sell)"""
    if request.order_type not in ["buy", "sell"]:
        raise HTTPException(
            status_code=400,
            detail="order_type must be 'buy' or 'sell'"
        )

    order = Order(
        user_id=request.user_id,
        stock_symbol=request.stock_symbol.upper(),
        quantity=request.quantity,
        price_at_purchase=request.price_at_purchase,
        order_type=request.order_type
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return order

@app.get("/data/orders/{user_id}")
def get_orders(user_id: int, db: Session = Depends(get_db)):
    """Gets all orders for a user"""
    orders = db.query(Order).filter(
        Order.user_id == user_id
    ).all()
    return orders

# ─── Resilience Events ──────────────────────────────────────────────────────────

@app.get("/data/resilience/events")
def get_resilience_events(limit: int = 50, db: Session = Depends(get_db)):
    """Returns recent healing/chaos events for the resilience dashboard"""
    events = (
        db.query(HealingEvent)
        .order_by(HealingEvent.timestamp.desc())
        .limit(min(limit, 200))
        .all()
    )
    return [
        {
            "id": e.id,
            "timestamp": e.timestamp.isoformat() if e.timestamp else None,
            "service_name": e.service_name,
            "event_type": e.event_type,
            "strategy": e.strategy,
            "recovery_time_seconds": float(e.recovery_time_seconds) if e.recovery_time_seconds is not None else None,
            "detail": e.detail,
        }
        for e in events
    ]

@app.get("/data/resilience/health")
def get_health_status(points: int = 60, db: Session = Depends(get_db)):
    """Latest status per service plus recent latency history, for the Phase 2 dashboard panel."""
    points = min(points, 200)
    services = []
    history = {}
    for name in ["auth_service", "user_service", "data_service", "api_gateway"]:
        rows = (
            db.query(HealthCheck)
            .filter(HealthCheck.service_name == name)
            .order_by(HealthCheck.timestamp.desc())
            .limit(points)
            .all()
        )
        rows.reverse()  # oldest first, ready for charting
        history[name] = [
            {
                "timestamp": r.timestamp.isoformat() if r.timestamp else None,
                "status": r.status,
                "latency_ms": float(r.latency_ms) if r.latency_ms is not None else None,
            }
            for r in rows
        ]
        if rows:
            last = rows[-1]
            services.append({
                "service_name": name,
                "status": last.status,
                "latency_ms": float(last.latency_ms) if last.latency_ms is not None else None,
                "timestamp": last.timestamp.isoformat() if last.timestamp else None,
            })
        else:
            services.append({"service_name": name, "status": "unknown", "latency_ms": None, "timestamp": None})
    return {"services": services, "history": history}

# Global crash flag
is_crashed = False

@app.api_route("/crash", methods=["GET", "POST"])
def crash_service():
    print("CHAOS: terminating data_service process", flush=True)
    os._exit(1)

@app.api_route("/recover", methods=["GET", "POST"])
def recover_service():
    return {"status": "service recovered"}

# Modify health check to respect crash flag
@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "data_service", "version": "2.0-real"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8003)