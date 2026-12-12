import os
from dotenv import load_dotenv

load_dotenv()

class Settings:
    MONGO_URI: str = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    DB_NAME: str = os.getenv("DB_NAME", "event_booking_db")
    TEST_DB_NAME: str = os.getenv("TEST_DB_NAME", "event_booking_test_db")
    JWT_SECRET: str = os.getenv("JWT_SECRET", "super-secret-jwt-key")
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    FEED_SYNC_INTERVAL: int = int(os.getenv("FEED_SYNC_INTERVAL", "300"))

settings = Settings()
