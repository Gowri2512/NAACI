from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import httpx
import uvicorn
import os
from dotenv import load_dotenv
from jose import JWTError, jwt
import time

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

# ─── Forwarding helper ─────────────────────────────────────────────────────────

async def forward(method: str, url: str, service: str, timeout: float = 5, **kwargs):
    """
    Calls a backend service and relays its real status code and JSON body.
    A 404 from the service stays a 404, a 401 stays a 401, and so on.
    """
    async with httpx.AsyncClient(timeout=timeout) as client:
        try:
            response = await client.request(method, url, **kwargs)
        except httpx.TimeoutException:
            raise HTTPException(status_code=504, detail=f"{service} timed out")
        except httpx.RequestError:
            raise HTTPException(status_code=503, detail=f"{service} unavailable")

    try:
        body = response.json()
    except ValueError:
        if response.status_code < 400:
            body = {}
        else:
            body = {"detail": f"{service} returned status {response.status_code}"}

    return JSONResponse(content=body, status_code=response.status_code)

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
            except Exception:
                results[name] = {"status": "unreachable"}

    return results

# ─── Auth Routes (Public — no token needed) ────────────────────────────────────

@app.post("/auth/register")
async def register(request: Request):
    """Forwards registration to auth service"""
    body = await request.json()
    return await forward("POST", f"{AUTH_URL}/auth/register", "Auth service", json=body)

@app.post("/auth/login")
async def login(request: Request):
    """Forwards login to auth service"""
    body = await request.json()
    return await forward("POST", f"{AUTH_URL}/auth/login", "Auth service", json=body)

# ─── User Routes (Protected — token required) ──────────────────────────────────

@app.post("/user/profile")
async def create_profile(request: Request, user=Depends(verify_token)):
    body = await request.json()
    return await forward("POST", f"{USER_URL}/user/profile", "User service", json=body)

@app.get("/user/profile/{user_id}")
async def get_profile(user_id: int, user=Depends(verify_token)):
    return await forward("GET", f"{USER_URL}/user/profile/{user_id}", "User service")

@app.post("/user/watchlist")
async def add_watchlist(request: Request, user=Depends(verify_token)):
    body = await request.json()
    return await forward("POST", f"{USER_URL}/user/watchlist", "User service", json=body)

@app.get("/user/watchlist/{user_id}")
async def get_watchlist(user_id: int, user=Depends(verify_token)):
    return await forward("GET", f"{USER_URL}/user/watchlist/{user_id}", "User service")

@app.delete("/user/watchlist/{user_id}/{symbol}")
async def remove_watchlist(user_id: int, symbol: str, user=Depends(verify_token)):
    return await forward("DELETE", f"{USER_URL}/user/watchlist/{user_id}/{symbol}", "User service")

@app.post("/user/portfolio")
async def add_portfolio(request: Request, user=Depends(verify_token)):
    body = await request.json()
    return await forward("POST", f"{USER_URL}/user/portfolio", "User service", json=body)

@app.get("/user/portfolio/{user_id}")
async def get_portfolio(user_id: int, user=Depends(verify_token)):
    return await forward("GET", f"{USER_URL}/user/portfolio/{user_id}", "User service")

@app.post("/user/alerts")
async def add_alert(request: Request, user=Depends(verify_token)):
    body = await request.json()
    return await forward("POST", f"{USER_URL}/user/alerts", "User service", json=body)

@app.get("/user/alerts/{user_id}")
async def get_alerts(user_id: int, user=Depends(verify_token)):
    return await forward("GET", f"{USER_URL}/user/alerts/{user_id}", "User service")

# ─── Data Routes (Protected — token required) ──────────────────────────────────

@app.get("/data/stocks")
async def get_stocks(market: str = "US", user=Depends(verify_token)):
    return await forward(
        "GET", f"{DATA_URL}/data/stocks", "Data service", params={"market": market},
    )

@app.get("/data/stocks")
async def get_stocks(market: str = "US", user=Depends(verify_token)):
    return await forward(
        "GET", f"{DATA_URL}/data/stocks", "Data service", params={"market": market},
    )

@app.get("/data/stocks/{symbol}/history")
async def get_stock_history(symbol: str, user=Depends(verify_token)):
    return await forward("GET", f"{DATA_URL}/data/stocks/{symbol}/history", "Data service", timeout=20)

@app.post("/data/orders")
async def place_order(request: Request, user=Depends(verify_token)):
    body = await request.json()
    return await forward("POST", f"{DATA_URL}/data/orders", "Data service", json=body)

@app.get("/data/orders/{user_id}")
async def get_orders(user_id: int, user=Depends(verify_token)):
    return await forward("GET", f"{DATA_URL}/data/orders/{user_id}", "Data service")

# ─── Resilience (public, for the dashboard) ────────────────────────────────────

@app.get("/resilience/events")
async def get_resilience_events(limit: int = 50):
    """Forwards resilience event history to data service — public, no auth required for dashboard use"""
    return await forward(
        "GET", f"{DATA_URL}/data/resilience/events", "Data service",
        timeout=10, params={"limit": limit},
    )

@app.get("/resilience/bandit")
async def get_bandit_status(history_limit: int = 300):
    """Forwards bandit confidence/drift data to data service (public, for the dashboard)"""
    return await forward(
        "GET", f"{DATA_URL}/data/resilience/bandit", "Data service",
        timeout=10, params={"history_limit": history_limit},
    )

@app.get("/resilience/health")
async def get_health_status(points: int = 60):
    """Forwards monitor health history to data service (public, for the dashboard)"""
    return await forward(
        "GET", f"{DATA_URL}/data/resilience/health", "Data service",
        timeout=10, params={"points": points},
    )

# ─── Live chart, summary, and "Break it" ───────────────────────────────────────

@app.get("/data/stocks/{symbol}/ticks")
async def get_stock_ticks(symbol: str, minutes: int = 400, user=Depends(verify_token)):
    return await forward(
        "GET", f"{DATA_URL}/data/stocks/{symbol}/ticks", "Data service",
        timeout=10, params={"minutes": minutes},
    )

@app.get("/resilience/summary")
async def get_resilience_summary():
    """Headline healing numbers (public, for the dashboard)"""
    return await forward(
        "GET", f"{DATA_URL}/data/resilience/summary", "Data service", timeout=10,
    )

BREAK_COOLDOWN_SECONDS = 45
_last_break = {"t": 0.0}


@app.post("/resilience/break")
async def break_a_service():
    """Crash user-service and record the outcome for the dashboard."""
    if os.getenv("BREAK_ENABLED", "0") != "1":
        return JSONResponse(
            status_code=403,
            content={"detail": "Break button is disabled"},
        )

    now = time.time()
    wait = BREAK_COOLDOWN_SECONDS - (now - _last_break["t"])
    if wait > 0:
        return JSONResponse(
            status_code=429,
            content={
                "detail": "Cooldown active",
                "retry_after_seconds": int(wait) + 1,
            },
        )

    _last_break["t"] = now
    event_type = "crash_indeterminate"
    detail = "Crash request outcome could not be confirmed"

    async with httpx.AsyncClient(timeout=3) as client:
        # Check that the target was healthy before the crash request.
        was_healthy = False
        try:
            health = await client.get(f"{USER_URL}/health")
            was_healthy = health.status_code == 200
        except httpx.RequestError:
            pass

        try:
            response = await client.post(f"{USER_URL}/crash")
            if response.status_code < 400:
                event_type = "crash_triggered"
                detail = "Crash endpoint returned a successful response"
            else:
                detail = f"Crash endpoint returned HTTP {response.status_code}"
        except httpx.RequestError:
            if was_healthy:
                # The service's /crash handler terminates its own process.
                event_type = "crash_triggered"
                detail = "Crash request connection closed after a healthy pre-check; verify service restart"
            else:
                detail = "Crash request failed and the service was not confirmed healthy beforehand"

        # Write the event to the Data Service.
        try:
            event_response = await client.post(
                f"{DATA_URL}/data/resilience/events",
                headers={
                    "X-Internal-Event-Token": os.getenv(
                        "INTERNAL_EVENT_TOKEN", ""
                    )
                },
                json={
                    "service_name": "user_service",
                    "event_type": event_type,
                    "strategy": None,
                    "detail": detail,
                },
            )
            event_response.raise_for_status()
        except (httpx.HTTPError, httpx.RequestError) as exc:
            print(f"Failed to record manual crash event: {exc}", flush=True)

    return {
        "status": "crash_sent",
        "target": "user_service",
        "event_type": event_type,
        "next_allowed_in_seconds": BREAK_COOLDOWN_SECONDS,
    }


# ─── Chaos / Recovery ───────────────────────────────────────────────────────────

@app.api_route("/crash", methods=["GET", "POST"])
def crash_service():
    print("CHAOS: terminating api_gateway process", flush=True)
    os._exit(1)

@app.api_route("/recover", methods=["GET", "POST"])
def recover_service():
    return {"status": "service recovered"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)