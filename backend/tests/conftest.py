import pytest
import mongomock
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings
from app.db import mongodb
from app.db.mongodb import get_database, init_indexes

test_client = mongomock.MongoClient()
test_db = test_client[settings.TEST_DB_NAME]

app.dependency_overrides[get_database] = lambda: test_db
mongodb.get_database = lambda: test_db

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
