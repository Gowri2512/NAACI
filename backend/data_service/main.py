from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from pydantic import BaseModel
from datetime import datetime, timedelta
import httpx
import uvicorn
import os
from dotenv import load_dotenv
from sqlalchemy import func
from database import get_db, engine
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

# Popular US and Indian stocks available in the app
AVAILABLE_STOCKS = [
    # US stocks
    "AAPL", "GOOGL", "MSFT", "AMZN", "TSLA",
    "META", "NVDA", "NFLX", "AMD", "INTC",

    # Indian stocks
    "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK",
    "SBIN", "BHARTIARTL", "ITC", "LT", "HINDUNILVR"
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

STALE_AFTER_SECONDS = 120  # 2 minutes


@app.get("/data/stocks/{symbol}")
def get_stock_price(symbol: str, db: Session = Depends(get_db)):
    """Read stock prices from Neon only; never call an external quote API."""
    symbol = symbol.upper()

    if symbol not in AVAILABLE_STOCKS:
        raise HTTPException(
            status_code=404,
            detail=f"{symbol} is not an available stock",
        )

    cached = (
        db.query(StockCache)
        .filter(StockCache.symbol == symbol)
        .first()
    )

    if not cached:
        raise HTTPException(
            status_code=503,
            detail=f"Price for {symbol} isn't available yet",
        )

    age = (
        datetime.utcnow() - cached.last_updated.replace(tzinfo=None)
    ).total_seconds()

    return {
        "symbol": cached.symbol,
        "company_name": cached.company_name,
        "current_price": cached.current_price,
        "price_change": cached.price_change,
        "price_change_percent": cached.price_change_percent,
        "volume": cached.volume,
        "cached": True,
        "stale": age > STALE_AFTER_SECONDS,
        "age_seconds": max(0, int(age)),
        "last_updated": cached.last_updated,
    }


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

@app.get("/data/resilience/bandit")
def get_bandit_status(history_limit: int = 300, db: Session = Depends(get_db)):
    """Bandit reasoning for the dashboard: current confidence per strategy,
    confidence history for charts, and any drift events."""
    history_limit = min(history_limit, 600)

    summary = []
    for name in ["RESTART", "STOP_START", "RECREATE"]:
        latest = (
            db.query(BanditLog)
            .filter(BanditLog.action == "ucb", BanditLog.strategy == name)
            .order_by(BanditLog.timestamp.desc())
            .first()
        )
        decisions = (
            db.query(func.count(BanditLog.id))
            .filter(BanditLog.action == "select", BanditLog.strategy == name)
            .scalar()
        )
        # Random-floor picks are logged without a confidence bonus
        explored = (
            db.query(func.count(BanditLog.id))
            .filter(BanditLog.action == "select", BanditLog.strategy == name,
                    BanditLog.confidence_bonus.is_(None))
            .scalar()
        )
        bonus = None
        if latest and latest.confidence_bonus is not None and latest.confidence_bonus < 999:
            bonus = float(latest.confidence_bonus)
        summary.append({
            "strategy": name,
            "score": float(latest.score) if latest else None,
            "uses": latest.uses if latest else 0,
            "confidence_bonus": bonus,
            "times_picked": decisions,
            "times_explored": explored,
        })

    rows = (
        db.query(BanditLog)
        .filter(BanditLog.action == "ucb", BanditLog.confidence_bonus < 999)
        .order_by(BanditLog.timestamp.desc())
        .limit(history_limit)
        .all()
    )
    history = [
        {
            "timestamp": r.timestamp.isoformat() if r.timestamp else None,
            "strategy": r.strategy,
            "confidence_bonus": float(r.confidence_bonus),
        }
        for r in reversed(rows)
    ]

    drift_rows = (
        db.query(BanditLog)
        .filter(BanditLog.drifted == True)
        .order_by(BanditLog.timestamp.desc())
        .limit(20)
        .all()
    )
    drift_events = [
        {
            "timestamp": d.timestamp.isoformat() if d.timestamp else None,
            "strategy": d.strategy,
            "service_name": d.service_name,
        }
        for d in drift_rows
    ]

    return {"strategies": summary, "history": history, "drift_events": drift_events}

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

# ─── Chaos / Recovery ───────────────────────────────────────────────────────────

@app.api_route("/crash", methods=["GET", "POST"])
def crash_service():
    print("CHAOS: terminating data_service process", flush=True)
    os._exit(1)

@app.api_route("/recover", methods=["GET", "POST"])
def recover_service():
    return {"status": "service recovered"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8003)