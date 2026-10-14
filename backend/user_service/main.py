from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from typing import List
import uvicorn
import os
from jose import JWTError, jwt
from dotenv import load_dotenv
import os

from database import get_db, engine
from models import Base, UserProfile, Watchlist, Portfolio, PriceAlert
from schemas import (
    ProfileCreate, ProfileResponse,
    WatchlistAdd, WatchlistResponse,
    PortfolioAdd, PortfolioResponse,
    AlertAdd, AlertResponse
)

load_dotenv()

Base.metadata.create_all(bind=engine)

app = FastAPI(title="NAACI Markets — User Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = os.getenv("ALGORITHM")

oauth2_scheme = HTTPBearer()


security = HTTPBearer(auto_error=True)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
):
    """Verify JWT and return the authenticated user's claims."""
    try:
        payload = jwt.decode(
            credentials.credentials,
            SECRET_KEY,
            algorithms=[ALGORITHM],
        )

        user_id = payload.get("user_id")
        if user_id is None:
            raise HTTPException(
                status_code=401,
                detail="Invalid token: missing user ID",
            )

        return payload

    except JWTError:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
        )


# ─── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "user_service",
        "version": "2.0-real"
    }

# ─── Profile ───────────────────────────────────────────────────────────────────

@app.post("/user/profile")
def create_profile(request: ProfileCreate, db: Session = Depends(get_db)):
    """Creates a user profile after registration"""
    existing = db.query(UserProfile).filter(
        UserProfile.user_id == request.user_id
    ).first()
    if existing:
        return existing
    profile = UserProfile(
        user_id=request.user_id,
        email=request.email,
        name=request.name,
        phone=request.phone
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile

@app.get("/user/profile/{user_id}")
def get_profile(user_id: int, db: Session = Depends(get_db)):
    """Gets a user's profile"""
    profile = db.query(UserProfile).filter(
        UserProfile.user_id == user_id
    ).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found")
    return profile

# ─── Watchlist ─────────────────────────────────────────────────────────────────


@app.post("/user/watchlist")
def add_to_watchlist(
    request: WatchlistAdd,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Adds a stock to the authenticated user's watchlist."""
    authenticated_user_id = int(current_user["user_id"])

    existing = db.query(Watchlist).filter(
        Watchlist.user_id == authenticated_user_id,
        Watchlist.stock_symbol == request.stock_symbol.upper()
    ).first()

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Stock already in watchlist"
        )

    item = Watchlist(
        user_id=authenticated_user_id,
        stock_symbol=request.stock_symbol.upper()
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@app.get("/user/watchlist/{user_id}")
def get_watchlist(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Gets the authenticated user's watchlist."""
    authenticated_user_id = int(current_user["user_id"])

    if user_id != authenticated_user_id:
        raise HTTPException(
            status_code=403,
            detail="You cannot access another user's watchlist"
        )

    return db.query(Watchlist).filter(
        Watchlist.user_id == authenticated_user_id
    ).all()


@app.delete("/user/watchlist/{user_id}/{symbol}")
def remove_from_watchlist(
    user_id: int,
    symbol: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Removes a stock from the authenticated user's watchlist."""
    authenticated_user_id = int(current_user["user_id"])

    if user_id != authenticated_user_id:
        raise HTTPException(
            status_code=403,
            detail="You cannot modify another user's watchlist"
        )

    item = db.query(Watchlist).filter(
        Watchlist.user_id == authenticated_user_id,
        Watchlist.stock_symbol == symbol.upper()
    ).first()

    if not item:
        raise HTTPException(
            status_code=404,
            detail="Stock not in watchlist"
        )

    db.delete(item)
    db.commit()
    return {"message": f"{symbol} removed from watchlist"}


@app.get("/user/watchlist/{user_id}")
def get_watchlist(user_id: int, db: Session = Depends(get_db)):
    """Gets all stocks in user's watchlist"""
    items = db.query(Watchlist).filter(
        Watchlist.user_id == user_id
    ).all()
    return items

@app.delete("/user/watchlist/{user_id}/{symbol}")
def remove_from_watchlist(user_id: int, symbol: str, db: Session = Depends(get_db)):
    """Removes a stock from user's watchlist"""
    item = db.query(Watchlist).filter(
        Watchlist.user_id == user_id,
        Watchlist.stock_symbol == symbol.upper()
    ).first()
    if not item:
        raise HTTPException(status_code=404, detail="Stock not in watchlist")
    db.delete(item)
    db.commit()
    return {"message": f"{symbol} removed from watchlist"}

# ─── Portfolio ─────────────────────────────────────────────────────────────────


# ─── Portfolio ────────────────────────────────────────────────────────────────

@app.post("/user/portfolio")
def add_to_portfolio(
    request: PortfolioAdd,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Adds a stock purchase to the authenticated user's portfolio."""
    authenticated_user_id = int(current_user["user_id"])

    if request.quantity <= 0:
        raise HTTPException(
            status_code=400,
            detail="Quantity must be greater than zero",
        )

    if request.buy_price <= 0:
        raise HTTPException(
            status_code=400,
            detail="Buy price must be greater than zero",
        )

    item = Portfolio(
        user_id=authenticated_user_id,
        stock_symbol=request.stock_symbol.upper(),
        quantity=request.quantity,
        buy_price=request.buy_price,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@app.get("/user/portfolio/{user_id}")
def get_portfolio(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """Gets the authenticated user's portfolio."""
    authenticated_user_id = int(current_user["user_id"])

    if user_id != authenticated_user_id:
        raise HTTPException(
            status_code=403,
            detail="You cannot access another user's portfolio",
        )

    return db.query(Portfolio).filter(
        Portfolio.user_id == authenticated_user_id
    ).all()


# ─── Price Alerts ──────────────────────────────────────────────────────────────


@app.post("/user/alerts")
def add_alert(
    request: AlertAdd,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if request.alert_type not in ["above", "below"]:
        raise HTTPException(
            status_code=400,
            detail="alert_type must be 'above' or 'below'",
        )

    user_id = int(current_user["user_id"])

    alert = PriceAlert(
        user_id=user_id,
        stock_symbol=request.stock_symbol.upper(),
        target_price=request.target_price,
        alert_type=request.alert_type,
    )

    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


@app.get("/user/alerts/{user_id}")
def get_alerts(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    authenticated_user_id = int(current_user["user_id"])

    if user_id != authenticated_user_id:
        raise HTTPException(
            status_code=403,
            detail="You cannot access another user's alerts",
        )

    return (
        db.query(PriceAlert)
        .filter(PriceAlert.user_id == authenticated_user_id)
        .all()
    )


@app.delete("/user/alerts/{alert_id}")
def delete_alert(
    alert_id: int,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    authenticated_user_id = int(current_user["user_id"])

    alert = (
        db.query(PriceAlert)
        .filter(
            PriceAlert.id == alert_id,
            PriceAlert.user_id == authenticated_user_id,
        )
        .first()
    )

    if not alert:
        raise HTTPException(
            status_code=404,
            detail="Alert not found",
        )

    db.delete(alert)
    db.commit()

    return {"message": "Alert deleted"}


# Global crash flag
is_crashed = False

@app.api_route("/crash", methods=["GET", "POST"])
def crash_service():
    print("CHAOS: terminating user_service process", flush=True)
    os._exit(1)

@app.api_route("/recover", methods=["GET", "POST"])
def recover_service():
    return {"status": "service recovered"}

# Modify health check to respect crash flag
@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "user_service", "version": "2.0-real"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8002)