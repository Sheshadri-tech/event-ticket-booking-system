import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient
from app.main import app
from app.core.config import settings
from app.db import mongodb
from app.db.mongodb import get_database, init_indexes

test_client = MongoClient(settings.MONGO_URI)
test_db = test_client[settings.TEST_DB_NAME]

def override_get_database():
    return test_db

app.dependency_overrides[get_database] = override_get_database
mongodb.get_database = override_get_database

@pytest.fixture(scope="session", autouse=True)
def setup_test_database():
    init_indexes(test_db)
    yield

@pytest.fixture(autouse=True)
def clean_db():
    for name in test_db.list_collection_names():
        if not name.startswith("system."):
            test_db[name].delete_many({})
    yield

@pytest.fixture
def client():
    return TestClient(app)
