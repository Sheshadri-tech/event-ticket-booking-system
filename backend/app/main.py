from contextlib import asynccontextmanager
import os
import asyncio
import sys

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.db.mongodb import get_database, init_indexes
from app.api.routes.auth import router as auth_router
from app.api.routes.events import router as events_router
from app.api.routes.bookings import router as bookings_router
from app.api.routes.users import router as users_router
from app.api.routes.holds import router as holds_router
from app.api.routes.organiser import router as organiser_router
from app.api.routes.gate import router as gate_router
from app.api.routes.admin import router as admin_router
from app.api.routes.ws import router as ws_router
from app.api.routes.notifications import router as notifications_router
from app.api.routes.payments import router as payments_router
from app.api.routes.feeds import router as feeds_router
from app.services.feed_worker import FeedWorker

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_indexes(get_database())
    worker_task = None
    if "pytest" not in sys.modules and os.getenv("DISABLE_FEED_WORKER", "false").lower() != "true":
        worker_task = asyncio.create_task(FeedWorker().run())
    yield
    if worker_task:
        worker_task.cancel()
        await asyncio.gather(worker_task, return_exceptions=True)

app = FastAPI(title="Event Ticket Booking System", lifespan=lifespan)

allowed_origins = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "*").split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(events_router)
app.include_router(bookings_router)
app.include_router(users_router)
app.include_router(holds_router)
app.include_router(organiser_router)
app.include_router(gate_router)
app.include_router(admin_router)
app.include_router(notifications_router)
app.include_router(payments_router)
app.include_router(ws_router)
app.include_router(feeds_router)

@app.get("/health")
def health_check():
    return {"status": "ok"}
