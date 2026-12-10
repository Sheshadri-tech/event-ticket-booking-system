import os
import subprocess
import zipfile

BASE_DIR = r"D:\event-ticket-booking-system"
ZIP_PATH = r"D:\event-ticket-booking-system-step2.zip"

files = {
    ".gitignore": """__pycache__/
*.py[cod]
venv/
.venv/
.pytest_cache/
node_modules/
dist/
build/
.env
.DS_Store
""",
    "backend/requirements.txt": """fastapi==0.115.0
uvicorn==0.30.6
pymongo==4.8.0
python-jose[cryptography]==3.3.0
passlib[bcrypt]==1.7.4
bcrypt==4.0.1
pydantic[email]==2.9.2
python-dotenv==1.0.1
pytest==8.3.3
httpx==0.27.2
""",
    "backend/.env": """MONGO_URI=mongodb://localhost:27017
DB_NAME=event_booking_db
TEST_DB_NAME=event_booking_test_db
JWT_SECRET=super-secret-jwt-key-change-in-prod
""",
    "backend/.env.example": """MONGO_URI=mongodb://localhost:27017
DB_NAME=event_booking_db
TEST_DB_NAME=event_booking_test_db
JWT_SECRET=super-secret-jwt-key-change-in-prod
""",
    "backend/app/__init__.py": "",
    "backend/app/core/__init__.py": "",
    "backend/app/db/__init__.py": "",
    "backend/tests/__init__.py": "",
    "backend/app/core/config.py": """import os
from dotenv import load_dotenv

load_dotenv()

class Settings:
    MONGO_URI: str = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    DB_NAME: str = os.getenv("DB_NAME", "event_booking_db")
    TEST_DB_NAME: str = os.getenv("TEST_DB_NAME", "event_booking_test_db")
    JWT_SECRET: str = os.getenv("JWT_SECRET", "super-secret-jwt-key")
    JWT_ALGORITHM: str = "HS256"

settings = Settings()
""",
    "backend/app/db/mongodb.py": """from pymongo import MongoClient
from app.core.config import settings

client = MongoClient(settings.MONGO_URI)
db = client[settings.DB_NAME]

def get_database():
    return db

def init_indexes(database):
    database["users"].create_index("email", unique=True)
    database["events"].create_index("event_code", unique=True)
""",
    "backend/app/main.py": """from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.db.mongodb import get_database, init_indexes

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

@app.get("/health")
def health_check():
    return {"status": "ok"}
""",
    "backend/tests/conftest.py": """import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient
from app.main import app
from app.core.config import settings
from app.db.mongodb import get_database, init_indexes

test_client = MongoClient(settings.MONGO_URI)
test_db = test_client[settings.TEST_DB_NAME]

def override_get_database():
    return test_db

app.dependency_overrides[get_database] = override_get_database

@pytest.fixture(autouse=True)
def clean_db():
    for collection in test_db.list_collection_names():
        test_db[collection].delete_many({})
    init_indexes(test_db)
    yield

@pytest.fixture
def client():
    return TestClient(app)
""",
    "backend/tests/test_health.py": """def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
"""
}

# 1. Create all folders and files
for rel_path, content in files.items():
    full_path = os.path.join(BASE_DIR, rel_path.replace("/", os.sep))
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    with open(full_path, "w", encoding="utf-8") as f:
        f.write(content)

# 2. Initialize Git, link remote, and make the Step 2 commit
def run_git(args):
    subprocess.run(["git"] + args, cwd=BASE_DIR, check=False)

if not os.path.exists(os.path.join(BASE_DIR, ".git")):
    run_git(["init"])
    run_git(["branch", "-M", "main"])
    run_git(["remote", "add", "origin", "https://github.com"])

run_git(["add", "."])
run_git([
    "commit",
    "-m", "chore: setup FastAPI backend and MongoDB connection",
    "-m", "Set up FastAPI structure, MongoDB indexes, and Pytest harness.",
    "-m", "Co-authored-by: Gemini <AI@users.noreply.github.com>"
])

# 3. Package everything (including .git) into a .zip file
with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as zf:
    for root, dirs, filenames in os.walk(BASE_DIR):
        if "venv" in dirs:
            dirs.remove("venv")
        for filename in filenames:
            filepath = os.path.join(root, filename)
            arcname = os.path.relpath(filepath, os.path.dirname(BASE_DIR))
            zf.write(filepath, arcname)

print(f"Done! Project created at {BASE_DIR}")
print(f"Zip file created at {ZIP_PATH}")
