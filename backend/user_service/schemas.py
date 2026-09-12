from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class ProfileCreate(BaseModel):
    user_id: int
    email: str
    name: str
    phone: Optional[str] = None

class ProfileResponse(BaseModel):
    id: int
    user_id: int
    email: str
    name: str
    phone: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True

class WatchlistAdd(BaseModel):
    user_id: int
    stock_symbol: str

class WatchlistResponse(BaseModel):
    id: int
    user_id: int
    stock_symbol: str
    added_at: datetime

    class Config:
        from_attributes = True

class PortfolioAdd(BaseModel):
    user_id: int
    stock_symbol: str
    quantity: int
    buy_price: float

class PortfolioResponse(BaseModel):
    id: int
    user_id: int
    stock_symbol: str
    quantity: int
    buy_price: float
    bought_at: datetime

    class Config:
        from_attributes = True

class AlertAdd(BaseModel):
    user_id: int
    stock_symbol: str
    target_price: float
    alert_type: str

class AlertResponse(BaseModel):
    id: int
    user_id: int
    stock_symbol: str
    target_price: float
    alert_type: str
    created_at: datetime

    class Config:
        from_attributes = True