from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from pydantic import BaseModel, EmailStr
import uvicorn
import os

from database import get_db, engine
from models import Base, User
from auth import hash_password, verify_password, create_access_token, verify_token

# Create all tables on startup
Base.metadata.create_all(bind=engine)

app = FastAPI(title="NAACI Markets — Auth Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"]
)

# ─── Request/Response Models ───────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    email: str
    password: str
    name: str

class LoginRequest(BaseModel):
    email: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    user_name: str
    user_email: str

# ─── Health Check ──────────────────────────────────────────────────────────────

# ─── Register ──────────────────────────────────────────────────────────────────

@app.post("/auth/register")
def register(request: RegisterRequest, db: Session = Depends(get_db)):
    # Check if email already exists
    existing = db.query(User).filter(User.email == request.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )

    # Hash password and create user
    hashed = hash_password(request.password)
    user = User(
        email=request.email,
        password_hash=hashed,
        name=request.name
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    return {
        "message": "User registered successfully",
        "user_id": user.id,
        "email": user.email,
        "name": user.name
    }

# ─── Login ─────────────────────────────────────────────────────────────────────

@app.post("/auth/login", response_model=TokenResponse)
def login(request: LoginRequest, db: Session = Depends(get_db)):
    # Find user by email
    user = db.query(User).filter(User.email == request.email).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )

    # Verify password
    if not verify_password(request.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )

    # Create JWT token
    token = create_access_token({"sub": user.email, "user_id": user.id})

    return {
        "access_token": token,
        "token_type": "bearer",
        "user_name": user.name,
        "user_email": user.email
    }

# ─── Verify Token ──────────────────────────────────────────────────────────────

@app.get("/auth/verify")
def verify(token: str):
    """
    Called by API gateway to verify if a user's token is valid.
    Returns user info if valid, 401 if not.
    """
    payload = verify_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token"
        )
    return {
        "valid": True,
        "email": payload.get("sub"),
        "user_id": payload.get("user_id")
    }

# Global crash flag
is_crashed = False

@app.api_route("/crash", methods=["GET", "POST"])
def crash_service():
    print("CHAOS: terminating auth_service process", flush=True)
    os._exit(1)

@app.api_route("/recover", methods=["GET", "POST"])
def recover_service():
    return {"status": "service recovered"}

# Modify health check to respect crash flag
@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "auth_service", "version": "2.0-real"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8001)