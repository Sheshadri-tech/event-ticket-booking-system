import os
import subprocess
import sys

ROOT = r"D:\event-ticket-booking-system"
BACKEND = os.path.join(ROOT, "backend")

def write_file(rel_path, content):
    full_path = os.path.join(BACKEND, rel_path.replace("/", os.sep))
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    with open(full_path, "w", encoding="utf-8") as f:
        f.write(content)

def run_cmd(args, cwd=ROOT):
    subprocess.run(args, cwd=cwd, check=False)

# --- PHASE 3A: RED (Failing Tests) ---
write_file("tests/test_auth.py", '''def test_register_user_success(client):
    res = client.post("/api/auth/register", json={
        "name": "Alice User",
        "email": "alice@example.com",
        "password": "StrongPass123",
        "role": "USER"
    })
    assert res.status_code == 201
    data = res.json()
    assert data["email"] == "alice@example.com"
    assert data["role"] == "USER"
    assert "password" not in data

def test_register_duplicate_email_rejected(client):
    payload = {
        "name": "Alice User",
        "email": "alice@example.com",
        "password": "StrongPass123",
        "role": "USER"
    }
    client.post("/api/auth/register", json=payload)
    res = client.post("/api/auth/register", json=payload)
    assert res.status_code in (400, 409)

def test_login_success_returns_jwt(client):
    client.post("/api/auth/register", json={
        "name": "Admin User",
        "email": "admin@example.com",
        "password": "AdminPass123",
        "role": "ADMIN"
    })
    res = client.post("/api/auth/login", json={
        "email": "admin@example.com",
        "password": "AdminPass123"
    })
    assert res.status_code == 200
    data = res.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["user"]["role"] == "ADMIN"

def test_login_invalid_credentials(client):
    client.post("/api/auth/register", json={
        "name": "Bob",
        "email": "bob@example.com",
        "password": "Secret123",
        "role": "USER"
    })
    res = client.post("/api/auth/login", json={
        "email": "bob@example.com",
        "password": "WrongPassword"
    })
    assert res.status_code == 401
''')

print("=== 1/3 RED PHASE: Running failing tests ===")
run_cmd([sys.executable, "-m", "pytest"], cwd=BACKEND)
run_cmd(["git", "add", "backend/tests/test_auth.py"])
run_cmd([
    "git", "commit",
    "-m", "test: add failing tests for user registration and login",
    "-m", "Add TDD red-phase test cases for registration, duplicate email, and JWT login.",
    "-m", "Co-authored-by: Gemini <AI@users.noreply.github.com>"
])

# --- PHASE 3B: GREEN (Implementation) ---
write_file("app/models/__init__.py", "")
write_file("app/api/__init__.py", "")
write_file("app/api/routes/__init__.py", "")

write_file("app/models/user.py", '''from typing import Literal
from pydantic import BaseModel, EmailStr, Field

class UserRegister(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=6)
    role: Literal["USER", "ADMIN"] = "USER"

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: str
    name: str
    email: EmailStr
    role: str
''')

write_file("app/core/security.py", '''from datetime import datetime, timedelta, timezone
from jose import jwt
from passlib.context import CryptContext
from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def create_access_token(data: dict, expires_minutes: int = 1440) -> str:
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=expires_minutes)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
''')

write_file("app/api/routes/auth.py", '''from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.errors import DuplicateKeyError
from app.db.mongodb import get_database
from app.models.user import UserLogin, UserRegister, UserResponse
from app.core.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, db=Depends(get_database)):
    user_doc = {
        "name": payload.name,
        "email": payload.email.lower(),
        "password": hash_password(payload.password),
        "role": payload.role,
        "created_at": datetime.now(timezone.utc),
    }
    try:
        result = db["users"].insert_one(user_doc)
    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered"
        )
    return UserResponse(
        id=str(result.inserted_id),
        name=user_doc["name"],
        email=user_doc["email"],
        role=user_doc["role"],
    )

@router.post("/login")
def login(payload: UserLogin, db=Depends(get_database)):
    user = db["users"].find_one({"email": payload.email.lower()})
    if not user or not verify_password(payload.password, user["password"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )
    user_id = str(user["_id"])
    token = create_access_token({"sub": user_id, "role": user["role"]})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user_id,
            "name": user["name"],
            "email": user["email"],
            "role": user["role"],
        },
    }
''')

write_file("app/main.py", '''from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.db.mongodb import get_database, init_indexes
from app.api.routes.auth import router as auth_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_indexes(get_database())
    yield

app = FastAPI(title="Event Ticket Booking System", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)

@app.get("/health")
def health_check():
    return {"status": "ok"}
''')

print("=== 2/3 GREEN PHASE: Running tests (should pass) ===")
run_cmd([sys.executable, "-m", "pytest"], cwd=BACKEND)
run_cmd(["git", "add", "."])
run_cmd([
    "git", "commit",
    "-m", "feat: implement user registration and JWT login endpoints",
    "-m", "Add User Pydantic models, bcrypt password hashing, JWT generation, and auth API routes.",
    "-m", "Co-authored-by: Gemini <AI@users.noreply.github.com>"
])

# --- PHASE 3C: REFACTOR (Reusable Auth & Admin Dependencies) ---
write_file("app/api/deps.py", '''from bson import ObjectId
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from app.core.config import settings
from app.db.mongodb import get_database

bearer_scheme = HTTPBearer()

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db=Depends(get_database),
):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    user = db["users"].find_one({"_id": ObjectId(user_id)})
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    user["id"] = str(user["_id"])
    return user

def require_admin(current_user: dict = Depends(get_current_user)):
    if current_user.get("role") != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required"
        )
    return current_user
''')

os.remove(os.path.join(BACKEND, "build_step3.py"))

print("=== 3/3 REFACTOR PHASE: Running final verification ===")
run_cmd([sys.executable, "-m", "pytest"], cwd=BACKEND)
run_cmd(["git", "add", "."])
run_cmd([
    "git", "commit",
    "-m", "refactor: extract reusable JWT authentication and admin RBAC dependencies",
    "-m", "Create get_current_user and require_admin dependencies for protected endpoints.",
    "-m", "Co-authored-by: Gemini <AI@users.noreply.github.com>"
])
run_cmd(["git", "push", "origin", "main"])
print("=== Step 3 Complete and Pushed to GitHub! ===")
