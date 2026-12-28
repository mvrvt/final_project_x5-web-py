from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from app.database import engine
from app.error_handlers import register_error_handlers
from app.routers.auth import router as auth_router
from app.routers.health import router as health_router
from app.routers.resources import router as resources_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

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
