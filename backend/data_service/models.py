from sqlalchemy import Column, Integer, String, Float, DateTime
from sqlalchemy.sql import func
from database import Base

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