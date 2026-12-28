from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from sqlalchemy import text

from app.config import settings
from app.database import engine
from app.error_handlers import register_error_handlers
from app.routers.auth import router as auth_router
from app.routers.bookings import router as bookings_router
from app.routers.equipment import router as equipment_router
from app.routers.health import router as health_router
from app.routers.resources import router as resources_router
from app.services.calendar import WorkingCalendar
from app.services.expiration import expiration_worker


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

        async with httpx.AsyncClient(
            base_url=settings.calendar_base_url,
            timeout=httpx.Timeout(2.0, connect=1.0),
        ) as client:
            app.state.calendar = WorkingCalendar(client)
            async with expiration_worker():
                yield

    finally:
        await engine.dispose()


app = FastAPI(
    title="Meeting Room Booking API",
    version="1.0.0",
    lifespan=lifespan,
)

register_error_handlers(app)
app.include_router(health_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(resources_router, prefix="/api/v1")
app.include_router(equipment_router, prefix="/api/v1")
app.include_router(bookings_router, prefix="/api/v1")
