from pymongo import MongoClient
from app.core.config import settings

client = MongoClient(settings.MONGO_URI)
db = client[settings.DB_NAME]

def get_database():
    return db

def init_indexes(database):
    database["users"].create_index("email", unique=True)
    database["events"].create_index("event_code", unique=True)
