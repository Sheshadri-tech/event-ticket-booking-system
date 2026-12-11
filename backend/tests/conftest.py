import pytest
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
        test_db.drop_collection(collection)
    init_indexes(test_db)
    yield

@pytest.fixture
def client():
    return TestClient(app)
