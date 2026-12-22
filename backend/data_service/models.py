from sqlalchemy import Column, Integer, String, Float, Numeric, DateTime, Boolean
from sqlalchemy.sql import func
from database import Base

class HealingEvent(Base):
    __tablename__ = "healing_events"
    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    service_name = Column(String, nullable=False)
    event_type = Column(String, nullable=False)
    strategy = Column(String, nullable=True)
    recovery_time_seconds = Column(Numeric, nullable=True)
    healing_duration_seconds = Column(Numeric, nullable=True)
    detail = Column(String, nullable=True)

class BanditLog(Base):
    __tablename__ = "bandit_log"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    action = Column(String, nullable=False)
    strategy = Column(String, nullable=False)
    score = Column(Numeric, nullable=False)
    confidence_bonus = Column(Numeric, nullable=True)
    uses = Column(Integer, nullable=False)
    drifted = Column(Boolean, default=False)
    recovery_time_seconds = Column(Numeric, nullable=True)
    service_name = Column(String, nullable=True)

class HealthCheck(Base):
    __tablename__ = "health_checks"
    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())
    service_name = Column(String, nullable=False)
    status = Column(String, nullable=False)
    latency_ms = Column(Numeric, nullable=True)

class StockCache(Base):
    """
    Stores recently fetched stock prices.
    So we don't hammer the API every second.
    Cache expires after 5 minutes.
    """
    __tablename__ = "stock_cache"

    symbol = Column(String(10), primary_key=True)
    company_name = Column(String(255))
    current_price = Column(Float)
    price_change = Column(Float)
    price_change_percent = Column(Float)
    volume = Column(String(50))
    last_updated = Column(DateTime, server_default=func.now(), onupdate=func.now())

class Order(Base):
    """Records every order placed by users"""
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=False)
    stock_symbol = Column(String(10), nullable=False)
    quantity = Column(Integer, nullable=False)
    price_at_purchase = Column(Float, nullable=False)
    order_type = Column(String(10), nullable=False)  # "buy" or "sell"
    created_at = Column(DateTime, server_default=func.now())