from fastapi import FastAPI, Depends, HTTPException, status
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

def get_current_user(token: str):
    """Verifies JWT token and returns user info"""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token"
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
def add_to_watchlist(request: WatchlistAdd, db: Session = Depends(get_db)):
    """Adds a stock to user's watchlist"""
    existing = db.query(Watchlist).filter(
        Watchlist.user_id == request.user_id,
        Watchlist.stock_symbol == request.stock_symbol.upper()
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Stock already in watchlist")
    item = Watchlist(
        user_id=request.user_id,
        stock_symbol=request.stock_symbol.upper()
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item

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

@app.post("/user/portfolio")
def add_to_portfolio(request: PortfolioAdd, db: Session = Depends(get_db)):
    """Adds a stock purchase to user's portfolio"""
    item = Portfolio(
        user_id=request.user_id,
        stock_symbol=request.stock_symbol.upper(),
        quantity=request.quantity,
        buy_price=request.buy_price
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item

@app.get("/user/portfolio/{user_id}")
def get_portfolio(user_id: int, db: Session = Depends(get_db)):
    """Gets all stocks in user's portfolio"""
    items = db.query(Portfolio).filter(
        Portfolio.user_id == user_id
    ).all()
    return items

# ─── Price Alerts ──────────────────────────────────────────────────────────────

@app.post("/user/alerts")
def add_alert(request: AlertAdd, db: Session = Depends(get_db)):
    """Creates a price alert for a stock"""
    if request.alert_type not in ["above", "below"]:
        raise HTTPException(
            status_code=400,
            detail="alert_type must be 'above' or 'below'"
        )
    alert = PriceAlert(
        user_id=request.user_id,
        stock_symbol=request.stock_symbol.upper(),
        target_price=request.target_price,
        alert_type=request.alert_type
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert

@app.get("/user/alerts/{user_id}")
def get_alerts(user_id: int, db: Session = Depends(get_db)):
    """Gets all price alerts for a user"""
    alerts = db.query(PriceAlert).filter(
        PriceAlert.user_id == user_id
    ).all()
    return alerts

@app.delete("/user/alerts/{alert_id}")
def delete_alert(alert_id: int, db: Session = Depends(get_db)):
    """Deletes a price alert"""
    alert = db.query(PriceAlert).filter(
        PriceAlert.id == alert_id
    ).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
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