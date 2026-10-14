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
    Checks all backend services and returns status,
    response latency, and the time of each health check.
    """
    from datetime import datetime, timezone
    import asyncio
    import time

    services = {
        "auth_service": AUTH_URL,
        "user_service": USER_URL,
        "data_service": DATA_URL,
    }

    checked_at = datetime.now(timezone.utc).isoformat()

    async def check_service(client, name, url):
        started = time.perf_counter()

        try:
            response = await client.get(f"{url}/health")
            latency_ms = round((time.perf_counter() - started) * 1000, 2)

            if response.status_code != 200:
                return {
                    "status": "unhealthy",
                    "latency_ms": latency_ms,
                    "last_checked": checked_at,
                    "http_status": response.status_code,
                }

            try:
                data = response.json()
            except ValueError:
                return {
                    "status": "unhealthy",
                    "latency_ms": latency_ms,
                    "last_checked": checked_at,
                    "error": "Invalid JSON health response",
                }

            service_status = data.get("status", "unknown")
            if service_status != "healthy":
                service_status = "unhealthy" if service_status != "unknown" else "unknown"

            result = {
                "status": service_status,
                "latency_ms": latency_ms,
                "last_checked": checked_at,
                "http_status": response.status_code,
            }

            if "version" in data:
                result["version"] = data["version"]

            return result

        except httpx.TimeoutException:
            return {
                "status": "timeout",
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                "last_checked": checked_at,
                "error": "Health check timed out",
            }
        except httpx.RequestError:
            return {
                "status": "unreachable",
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                "last_checked": checked_at,
                "error": "Could not connect to service",
            }

    async with httpx.AsyncClient(timeout=3) as client:
        names = list(services.keys())
        checks = [
            check_service(client, name, services[name])
            for name in names
        ]
        responses = await asyncio.gather(*checks)

    results = dict(zip(names, responses))
    results["overall_status"] = (
        "healthy"
        if all(results[name]["status"] == "healthy" for name in names)
        else "degraded"
    )
    results["last_checked"] = checked_at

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
    return await forward(
        "POST",
        f"{USER_URL}/user/watchlist",
        "User service",
        json=body,
        headers={"Authorization": request.headers.get("Authorization", "")},
    )


@app.get("/user/watchlist/{user_id}")
async def get_watchlist(
    user_id: int,
    request: Request,
    user=Depends(verify_token),
):
    return await forward(
        "GET",
        f"{USER_URL}/user/watchlist/{user_id}",
        "User service",
        headers={"Authorization": request.headers.get("Authorization", "")},
    )


@app.delete("/user/watchlist/{user_id}/{symbol}")
async def remove_watchlist(
    user_id: int,
    symbol: str,
    request: Request,
    user=Depends(verify_token),
):
    return await forward(
        "DELETE",
        f"{USER_URL}/user/watchlist/{user_id}/{symbol}",
        "User service",
        headers={"Authorization": request.headers.get("Authorization", "")},
    )



@app.post("/user/portfolio")
async def add_portfolio(request: Request, user=Depends(verify_token)):
    body = await request.json()
    return await forward(
        "POST",
        f"{USER_URL}/user/portfolio",
        "User service",
        json=body,
        headers={"Authorization": request.headers.get("Authorization", "")},
    )


@app.get("/user/portfolio/{user_id}")
async def get_portfolio(
    user_id: int,
    request: Request,
    user=Depends(verify_token),
):
    return await forward(
        "GET",
        f"{USER_URL}/user/portfolio/{user_id}",
        "User service",
        headers={"Authorization": request.headers.get("Authorization", "")},
    )



@app.post("/user/alerts")
async def add_alert(request: Request, user=Depends(verify_token)):
    body = await request.json()
    return await forward(
        "POST",
        f"{USER_URL}/user/alerts",
        "User service",
        json=body,
        headers={"Authorization": request.headers.get("Authorization", "")},
    )



@app.get("/user/alerts/{user_id}")
async def get_alerts(
    user_id: int,
    request: Request,
    user=Depends(verify_token),
):
    return await forward(
        "GET",
        f"{USER_URL}/user/alerts/{user_id}",
        "User service",
        headers={"Authorization": request.headers.get("Authorization", "")},
    )



@app.delete("/user/alerts/{alert_id}")
async def delete_alert(
    alert_id: int,
    request: Request,
    user=Depends(verify_token),
):
    return await forward(
        "DELETE",
        f"{USER_URL}/user/alerts/{alert_id}",
        "User service",
        headers={"Authorization": request.headers.get("Authorization", "")},
    )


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


@app.get("/resilience/summary")
async def get_resilience_summary():
    """Forwards resilience summary metrics to the dashboard."""
    return await forward(
        "GET",
        f"{DATA_URL}/data/resilience/summary",
        "Data service",
        timeout=10,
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
    """Crash user-service on purpose so visitors can watch it self-heal.
    Off by default: only works while BREAK_ENABLED=1 is set on the gateway."""
    if os.getenv("BREAK_ENABLED", "0") != "1":
        return JSONResponse(status_code=403, content={"detail": "Break button is disabled"})
    now = time.time()
    wait = BREAK_COOLDOWN_SECONDS - (now - _last_break["t"])
    if wait > 0:
        return JSONResponse(
            status_code=429,
            content={"detail": "Cooldown active", "retry_after_seconds": int(wait) + 1},
        )
    _last_break["t"] = now
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            await client.post(f"{USER_URL}/crash")
    except Exception:
        pass  # the process exits mid-request, so an error here is expected
    return {
        "status": "crash_sent",
        "target": "user_service",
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