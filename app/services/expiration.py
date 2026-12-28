import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from datetime import timedelta

from sqlalchemy.exc import SQLAlchemyError

from app.database import SessionFactory
from app.repositories.bookings import BookingRepository

logger = logging.getLogger(__name__)
PENDING_LIFETIME = timedelta(minutes=15)
CHECK_INTERVAL_SECONDS = 5


async def cancel_expired_bookings() -> int:
    async with SessionFactory.begin() as session:
        return await BookingRepository(session).cancel_expired(PENDING_LIFETIME)


async def run_expiration() -> None:
    while True:
        try:
            count = await cancel_expired_bookings()
            if count:
                logger.info("Cancelled %d expired bookings", count)
        except SQLAlchemyError:
            logger.exception("Could not cancel expired bookings")
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)


@asynccontextmanager
async def expiration_worker():
    task = asyncio.create_task(run_expiration(), name="booking-expiration")
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
