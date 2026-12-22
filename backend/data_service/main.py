from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from pydantic import BaseModel
from datetime import datetime, timedelta, timezone
import httpx
import uvicorn
import os
from dotenv import load_dotenv
from sqlalchemy import func, text
from database import get_db, engine
from models import Base, StockCache, Order, HealingEvent, BanditLog, HealthCheck
from fastapi import Header

load_dotenv()


import time

for attempt in range(1, 11):
    try:
        Base.metadata.create_all(bind=engine)
        print("Database initialized successfully.")
        break
    except Exception as exc:
        if attempt == 10:
            raise
        print(f"Database connection attempt {attempt}/10 failed: {exc}")
        time.sleep(5)


app = FastAPI(title="NAACI Markets — Data Service")


def _utc_datetime(value):
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _utc_isoformat(value):
    return _utc_datetime(value).isoformat() if value is not None else None


# ─── Safe Resilience Simulation ─────────────────────────

SIMULATABLE_SERVICES = {
    "api_gateway",
    "auth_service",
    "user_service",
    "data_service",
}

SIMULATED_FAILURES = {}

@app.post("/data/resilience/simulate-failure")
def simulate_failure(
    payload: dict,
    x_internal_event_token: str = Header(default=""),
    db: Session = Depends(get_db),
):
    expected_token = os.getenv("INTERNAL_EVENT_TOKEN", "")

    if not expected_token or x_internal_event_token != expected_token:
        raise HTTPException(status_code=403, detail="Forbidden")

    service_name = payload.get("service_name")

    if service_name not in SIMULATABLE_SERVICES:
        raise HTTPException(status_code=400, detail="Invalid service_name")

    if service_name in SIMULATED_FAILURES:
        raise HTTPException(status_code=409, detail="Service already has a simulated failure")

    SIMULATED_FAILURES[service_name] = {
        "status": "unhealthy",
        "started_at": _utc_isoformat(datetime.now(timezone.utc)),
    }

    event = HealingEvent(
        service_name=service_name,
        event_type="simulated_failure",
        detail="Controlled simulated service failure triggered",
    )
    db.add(event)
    db.commit()

    return {
        "status": "simulated_failure",
        "service_name": service_name,
        "detail": "A simulated failure was activated. No container was stopped.",
    }

@app.get("/data/resilience/simulated-failures")
def get_simulated_failures(
    x_internal_event_token: str = Header(default=""),
):
    expected_token = os.getenv("INTERNAL_EVENT_TOKEN", "")

    if not expected_token or x_internal_event_token != expected_token:
        raise HTTPException(status_code=403, detail="Forbidden")

    return {
        "services": SIMULATED_FAILURES
    }

@app.post("/data/resilience/simulate-recovery")
def simulate_recovery(
    payload: dict,
    x_internal_event_token: str = Header(default=""),
    db: Session = Depends(get_db),
):
    expected_token = os.getenv("INTERNAL_EVENT_TOKEN", "")

    if not expected_token or x_internal_event_token != expected_token:
        raise HTTPException(status_code=403, detail="Forbidden")

    service_name = payload.get("service_name")
    strategy = payload.get("strategy", "RESTART")

    if service_name not in SIMULATABLE_SERVICES:
        raise HTTPException(status_code=400, detail="Invalid service_name")

    failure = SIMULATED_FAILURES.get(service_name)

    if not failure:
        raise HTTPException(status_code=409, detail="No simulated failure is active")

    started_at = _utc_datetime(datetime.fromisoformat(failure["started_at"]))
    recovery_time = (
        datetime.now(timezone.utc) - started_at
    ).total_seconds()

    del SIMULATED_FAILURES[service_name]

    event = HealingEvent(
        service_name=service_name,
        event_type="heal_success",
        strategy=strategy,
        recovery_time_seconds=recovery_time,
        detail=f"Simulated failure recovered using {strategy}",
    )
    db.add(event)
    db.commit()

    return {
        "status": "recovered",
        "service_name": service_name,
        "strategy": strategy,
        "recovery_time_seconds": round(recovery_time, 2),
    }

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

ALPHA_VANTAGE_KEY = os.getenv("ALPHA_VANTAGE_KEY")
ALPHA_VANTAGE_URL = "https://www.alphavantage.co/query"

US_STOCKS = [
    "AAPL", "GOOGL", "MSFT", "AMZN", "TSLA",
    "META", "NVDA", "NFLX", "AMD", "INTC",
]
INDIAN_STOCKS = [
    "RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK",
    "SBIN", "BHARTIARTL", "ITC", "LT", "HINDUNILVR",
]
AVAILABLE_STOCKS = US_STOCKS + INDIAN_STOCKS

CURRENCY = {"NSE": "INR", "US": "USD"}
# Verified October 2026 NSE holidays only; extend this set as needed.
NSE_HOLIDAYS = {"2026-10-02", "2026-10-20"}

# ─── Market helpers ────────────────────────────────────────────────────────────

def market_for(symbol: str) -> str:
    return "NSE" if symbol in INDIAN_STOCKS else "US"


def _nth_sunday(year: int, month: int, n: int) -> datetime:
    first = datetime(year, month, 1)
    first_sunday = first + timedelta(days=(6 - first.weekday()) % 7)
    return first_sunday + timedelta(weeks=n - 1)


def _us_dst_active(utc_now: datetime) -> bool:
    """US daylight time: second Sunday of March to first Sunday of November."""
    start = _nth_sunday(utc_now.year, 3, 2).replace(hour=7)   # 2:00 AM EST = 07:00 UTC
    end = _nth_sunday(utc_now.year, 11, 1).replace(hour=6)    # 2:00 AM EDT = 06:00 UTC
    return start <= utc_now < end


def market_is_open(market: str) -> bool:
    now = datetime.utcnow()
    if market == "NSE":
        local = now + timedelta(hours=5, minutes=30)
        if local.weekday() >= 5 or local.strftime("%Y-%m-%d") in NSE_HOLIDAYS:
            return False
        minutes = local.hour * 60 + local.minute
        return 9 * 60 + 15 <= minutes < 15 * 60 + 30
    local = now + timedelta(hours=-4 if _us_dst_active(now) else -5)
    if local.weekday() >= 5:
        return False
    minutes = local.hour * 60 + local.minute
    return 9 * 60 + 30 <= minutes < 16 * 60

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
def get_available_stocks(market: str = "US"):
    """Symbols for one market. Default is US, so existing clients are unaffected."""
    key = market.upper()
    if key == "IN":
        key = "NSE"
    if key not in ("US", "NSE"):
        raise HTTPException(status_code=400, detail="market must be US or NSE")
    return {
        "market": key,
        "currency": CURRENCY[key],
        "stocks": INDIAN_STOCKS if key == "NSE" else US_STOCKS,
        "markets": {"US": US_STOCKS, "NSE": INDIAN_STOCKS},
    }

# ─── Stock Price ───────────────────────────────────────────────────────────────

STALE_AFTER_SECONDS = 120  # only meaningful while the market is open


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

    market = market_for(symbol)
    is_open = market_is_open(market)

    return {
        "symbol": cached.symbol,
        "company_name": cached.company_name,
        "market": market,
        "currency": CURRENCY[market],
        "market_open": is_open,
        "current_price": cached.current_price,
        "price_change": cached.price_change,
        "price_change_percent": cached.price_change_percent,
        "volume": cached.volume,
        "cached": True,
        "stale": is_open and age > STALE_AFTER_SECONDS,
        "age_seconds": max(0, int(age)),
        "last_updated": _utc_isoformat(cached.last_updated),
        "last_updated_utc": _utc_isoformat(cached.last_updated),
    }


# ─── Live chart ticks ──────────────────────────────────────────────────────────

@app.get("/data/stocks/{symbol}/ticks")
def get_stock_ticks(symbol: str, minutes: int = 400, db: Session = Depends(get_db)):
    """One price point per minute for the live chart, anchored at the last stored
    tick so a closed market still shows the most recent session."""
    symbol = symbol.upper()

    if symbol not in AVAILABLE_STOCKS:
        raise HTTPException(
            status_code=404,
            detail=f"{symbol} is not an available stock",
        )

    minutes = max(5, min(minutes, 1440))
    market = market_for(symbol)
    base = {
        "symbol": symbol,
        "market": market,
        "currency": CURRENCY[market],
        "market_open": market_is_open(market),
    }

    last = db.execute(
        text("SELECT max(ts) FROM price_ticks WHERE symbol = :s"), {"s": symbol}
    ).scalar()
    if last is None:
        return {**base, "points": [], "last_tick": None}

    rows = db.execute(
        text(
            "SELECT date_trunc('minute', ts) AS t, "
            "(array_agg(price ORDER BY ts DESC, id DESC))[1] AS p "
            "FROM price_ticks WHERE symbol = :s AND ts >= :since "
            "GROUP BY 1 ORDER BY 1"
        ),
        {"s": symbol, "since": last - timedelta(minutes=minutes)},
    ).fetchall()

    return {
        **base,
        "points": [{"t": _utc_isoformat(r[0]), "p": round(float(r[1]), 2)} for r in rows],
        "last_tick": _utc_isoformat(last),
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
            "timestamp": _utc_isoformat(e.timestamp),
            "service_name": e.service_name,
            "event_type": e.event_type,
            "strategy": e.strategy,
            "recovery_time_seconds": float(e.recovery_time_seconds) if e.recovery_time_seconds is not None else None,
            "healing_duration_seconds": float(e.healing_duration_seconds) if e.healing_duration_seconds is not None else None,
            "detail": e.detail,
        }
        for e in events
    ]


@app.post("/data/resilience/events")
def create_resilience_event(
    payload: dict,
    x_internal_event_token: str = Header(default=""),
    db: Session = Depends(get_db),
):
    expected_token = os.getenv("INTERNAL_EVENT_TOKEN", "")

    if not expected_token or x_internal_event_token != expected_token:
        raise HTTPException(status_code=403, detail="Forbidden")

    service_name = payload.get("service_name")
    event_type = payload.get("event_type")

    if not service_name or not event_type:
        raise HTTPException(
            status_code=400,
            detail="service_name and event_type are required",
        )

    event = HealingEvent(
        service_name=service_name,
        event_type=event_type,
        strategy=payload.get("strategy"),
        recovery_time_seconds=payload.get("recovery_time_seconds"),
        healing_duration_seconds=payload.get("healing_duration_seconds"),
        detail=payload.get("detail"),
    )

    db.add(event)
    db.commit()
    db.refresh(event)

    return {
        "id": event.id,
        "service_name": event.service_name,
        "event_type": event.event_type,
        "recovery_time_seconds": float(event.recovery_time_seconds) if event.recovery_time_seconds is not None else None,
        "healing_duration_seconds": float(event.healing_duration_seconds) if event.healing_duration_seconds is not None else None,
        "detail": event.detail,
    }


@app.get("/data/resilience/summary")
def get_resilience_summary(db: Session = Depends(get_db)):
    """Headline numbers for the dashboard: total heals, failures, average recovery."""
    rows = (
        db.query(
            HealingEvent.strategy,
            func.count(HealingEvent.id),
            func.avg(HealingEvent.recovery_time_seconds),
            func.avg(HealingEvent.healing_duration_seconds),
        )
        .filter(HealingEvent.event_type == "heal_success")
        .group_by(HealingEvent.strategy)
        .all()
    )
    by_strategy = [
        {
            "strategy": strategy,
            "count": int(count),
            "avg_recovery_seconds": round(float(avg_recovery), 1) if avg_recovery is not None else None,
            "avg_healing_duration_seconds": round(float(avg_healing), 1) if avg_healing is not None else None,
        }
        for strategy, count, avg_recovery, avg_healing in rows
    ]
    total = sum(item["count"] for item in by_strategy)
    failed = (
        db.query(func.count(HealingEvent.id))
        .filter(HealingEvent.event_type == "heal_failed")
        .scalar()
    ) or 0
    overall = (
        db.query(func.avg(HealingEvent.recovery_time_seconds))
        .filter(HealingEvent.event_type == "heal_success")
        .scalar()
    )
    overall_healing = (
        db.query(func.avg(HealingEvent.healing_duration_seconds))
        .filter(HealingEvent.event_type == "heal_success")
        .scalar()
    )
    last = db.query(func.max(HealingEvent.timestamp)).scalar()
    return {
        "total_heals": total,
        "failed_heals": int(failed),
        "avg_recovery_seconds": round(float(overall), 1) if overall is not None else None,
        "avg_healing_duration_seconds": round(float(overall_healing), 1) if overall_healing is not None else None,
        "by_strategy": by_strategy,
        "last_event": _utc_isoformat(last),
    }

@app.get("/data/resilience/bandit")
def get_bandit_status(history_limit: int = 300, db: Session = Depends(get_db)):
    """Bandit reasoning for the dashboard: latest score and confidence per strategy,
    confidence history for charts, and any drift events."""
    history_limit = min(history_limit, 600)

    summary = []
    for name in ["RESTART", "STOP_START", "RECREATE"]:
        latest = (
            db.query(BanditLog)
            .filter(
                BanditLog.action.in_(("ucb", "update")),
                BanditLog.strategy == name,
            )
            .order_by(BanditLog.timestamp.desc(), BanditLog.id.desc())
            .first()
        )
        latest_ucb = (
            db.query(BanditLog)
            .filter(BanditLog.action == "ucb", BanditLog.strategy == name)
            .order_by(BanditLog.timestamp.desc(), BanditLog.id.desc())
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
        if (
            latest_ucb
            and latest_ucb.confidence_bonus is not None
            and latest_ucb.confidence_bonus < 999
        ):
            bonus = float(latest_ucb.confidence_bonus)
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
        .order_by(BanditLog.timestamp.desc(), BanditLog.id.desc())
        .limit(history_limit)
        .all()
    )
    history = [
        {
            "timestamp": _utc_isoformat(r.timestamp),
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
            "timestamp": _utc_isoformat(d.timestamp),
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
                "timestamp": _utc_isoformat(r.timestamp),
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
                "timestamp": _utc_isoformat(last.timestamp),
            })
        else:
            services.append({"service_name": name, "status": "unknown", "latency_ms": None, "timestamp": None})
    return {"services": services, "history": history}

# ─── Chaos / Recovery ───────────────────────────────────────────────────────────
# Real crash and recovery endpoints intentionally disabled.
# The dashboard uses controlled simulation endpoints instead.

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8003)