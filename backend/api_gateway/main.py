from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import httpx
import uvicorn
import os
from dotenv import load_dotenv
from jose import JWTError, jwt

load_dotenv()

app = FastAPI(title="NAACI Markets — API Gateway")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

# Service URLs
AUTH_URL  = os.getenv("AUTH_SERVICE_URL")
USER_URL  = os.getenv("USER_SERVICE_URL")
DATA_URL  = os.getenv("DATA_SERVICE_URL")

SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM  = os.getenv("ALGORITHM")

security = HTTPBearer(auto_error=False)

# ─── Token Verification ────────────────────────────────────────────────────────

def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """
    Verifies JWT token from request header.
    Returns user payload if valid.
    Raises 401 if invalid or missing.
    """
    if not credentials:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(
            credentials.credentials,
            SECRET_KEY,
            algorithms=[ALGORITHM]
        )
        return payload
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

# ─── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "api_gateway",
        "version": "2.0-real"
    }

@app.get("/status")
async def get_all_status():
    """
    Checks health of all services simultaneously.
    This is what the monitoring dashboard calls.
    """
    results = {}
    services = {
        "auth_service": AUTH_URL,
        "user_service": USER_URL,
        "data_service": DATA_URL,
    }

    async with httpx.AsyncClient(timeout=3) as client:
        for name, url in services.items():
            try:
                response = await client.get(f"{url}/health")
                data = response.json()
                results[name] = {
                    "status": data.get("status", "unknown"),
                    "version": data.get("version", "unknown")
                }
            except:
                results[name] = {"status": "unreachable"}

    return results

# ─── Auth Routes (Public — no token needed) ────────────────────────────────────

@app.post("/auth/register")
async def register(request: Request):
    """Forwards registration to auth service"""
    body = await request.json()
    async with httpx.AsyncClient(timeout=5) as client:
        try:
            response = await client.post(f"{AUTH_URL}/auth/register", json=body)
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="Auth service unavailable")

@app.post("/auth/login")
async def login(request: Request):
    """Forwards login to auth service"""
    body = await request.json()
    async with httpx.AsyncClient(timeout=5) as client:
        try:
            response = await client.post(f"{AUTH_URL}/auth/login", json=body)
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="Auth service unavailable")

# ─── User Routes (Protected — token required) ──────────────────────────────────

@app.post("/user/profile")
async def create_profile(request: Request, user=Depends(verify_token)):
    body = await request.json()
    async with httpx.AsyncClient(timeout=5) as client:
        try:
            response = await client.post(f"{USER_URL}/user/profile", json=body)
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="User service unavailable")

@app.get("/user/profile/{user_id}")
async def get_profile(user_id: int, user=Depends(verify_token)):
    async with httpx.AsyncClient(timeout=5) as client:
        try:
            response = await client.get(f"{USER_URL}/user/profile/{user_id}")
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="User service unavailable")

@app.post("/user/watchlist")
async def add_watchlist(request: Request, user=Depends(verify_token)):
    body = await request.json()
    async with httpx.AsyncClient(timeout=5) as client:
        try:
            response = await client.post(f"{USER_URL}/user/watchlist", json=body)
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="User service unavailable")

@app.get("/user/watchlist/{user_id}")
async def get_watchlist(user_id: int, user=Depends(verify_token)):
    async with httpx.AsyncClient(timeout=5) as client:
        try:
            response = await client.get(f"{USER_URL}/user/watchlist/{user_id}")
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="User service unavailable")

@app.delete("/user/watchlist/{user_id}/{symbol}")
async def remove_watchlist(user_id: int, symbol: str, user=Depends(verify_token)):
    async with httpx.AsyncClient(timeout=5) as client:
        try:
            response = await client.delete(f"{USER_URL}/user/watchlist/{user_id}/{symbol}")
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="User service unavailable")

@app.post("/user/portfolio")
async def add_portfolio(request: Request, user=Depends(verify_token)):
    body = await request.json()
    async with httpx.AsyncClient(timeout=5) as client:
        try:
            response = await client.post(f"{USER_URL}/user/portfolio", json=body)
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="User service unavailable")

@app.get("/user/portfolio/{user_id}")
async def get_portfolio(user_id: int, user=Depends(verify_token)):
    async with httpx.AsyncClient(timeout=5) as client:
        try:
            response = await client.get(f"{USER_URL}/user/portfolio/{user_id}")
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="User service unavailable")

@app.post("/user/alerts")
async def add_alert(request: Request, user=Depends(verify_token)):
    body = await request.json()
    async with httpx.AsyncClient(timeout=5) as client:
        try:
            response = await client.post(f"{USER_URL}/user/alerts", json=body)
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="User service unavailable")

@app.get("/user/alerts/{user_id}")
async def get_alerts(user_id: int, user=Depends(verify_token)):
    async with httpx.AsyncClient(timeout=5) as client:
        try:
            response = await client.get(f"{USER_URL}/user/alerts/{user_id}")
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="User service unavailable")

# ─── Data Routes (Protected — token required) ──────────────────────────────────

@app.get("/data/stocks")
async def get_stocks(user=Depends(verify_token)):
    async with httpx.AsyncClient(timeout=5) as client:
        try:
            response = await client.get(f"{DATA_URL}/data/stocks")
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="Data service unavailable")

@app.get("/data/stocks/{symbol}")
async def get_stock_price(symbol: str, user=Depends(verify_token)):
    async with httpx.AsyncClient(timeout=15) as client:
        try:
            response = await client.get(f"{DATA_URL}/data/stocks/{symbol}")
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="Data service unavailable")

@app.get("/data/stocks/{symbol}/history")
async def get_stock_history(symbol: str, user=Depends(verify_token)):
    async with httpx.AsyncClient(timeout=20) as client:
        try:
            response = await client.get(f"{DATA_URL}/data/stocks/{symbol}/history")
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="Data service unavailable")

@app.post("/data/orders")
async def place_order(request: Request, user=Depends(verify_token)):
    body = await request.json()
    async with httpx.AsyncClient(timeout=5) as client:
        try:
            response = await client.post(f"{DATA_URL}/data/orders", json=body)
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="Data service unavailable")

@app.get("/data/orders/{user_id}")
async def get_orders(user_id: int, user=Depends(verify_token)):
    async with httpx.AsyncClient(timeout=5) as client:
        try:
            response = await client.get(f"{DATA_URL}/data/orders/{user_id}")
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="Data service unavailable")

@app.get("/resilience/events")
async def get_resilience_events(limit: int = 50):
    """Forwards resilience event history to data service — public, no auth required for dashboard use"""
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            response = await client.get(f"{DATA_URL}/data/resilience/events", params={"limit": limit})
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="Data service unavailable")

@app.get("/resilience/bandit")
async def get_bandit_status(history_limit: int = 300):
    """Forwards bandit confidence/drift data to data service (public, for the dashboard)"""
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            response = await client.get(
                f"{DATA_URL}/data/resilience/bandit",
                params={"history_limit": history_limit},
            )
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="Data service unavailable")

@app.get("/resilience/health")
async def get_health_status(points: int = 60):
    """Forwards monitor health history to data service (public, for the dashboard)"""
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            response = await client.get(
                f"{DATA_URL}/data/resilience/health", params={"points": points}
            )
            return response.json()
        except httpx.ConnectError:
            raise HTTPException(status_code=503, detail="Data service unavailable")

# Global crash flag
is_crashed = False

@app.api_route("/crash", methods=["GET", "POST"])
def crash_service():
    print("CHAOS: terminating api_gateway process", flush=True)
    os._exit(1)

@app.api_route("/recover", methods=["GET", "POST"])
def recover_service():
    return {"status": "service recovered"}

# Modify health check to respect crash flag
@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "api_gateway", "version": "2.0-real"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)