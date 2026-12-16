import asyncio
import logging
import os

import httpx
from sqlalchemy import select

import models
from database import SessionLocal

logger = logging.getLogger("notifications")

# How long a "send" takes. Real email servers are slow, so we simulate that.
NOTIFY_DELAY_SECONDS = float(os.getenv("NOTIFY_DELAY_SECONDS", "2"))


async def record(kind: str, recipient: str, message: str, status: str) -> None:
    """Save what happened. A background job opens its OWN database session,
    because the request's session is already closed by now."""
    async with SessionLocal() as db:
        db.add(models.Notification(kind=kind, recipient=recipient, message=message, status=status))
        await db.commit()


async def send_email(recipient: str, subject: str) -> None:
    """Pretend to send an email. Swap this body for a real SMTP call later."""
    await asyncio.sleep(NOTIFY_DELAY_SECONDS)
    logger.info("EMAIL to=%s subject=%s", recipient, subject)


async def email_one(kind: str, recipient: str, subject: str) -> None:
    try:
        await send_email(recipient, subject)
        await record(kind, recipient, subject, "sent")
    except Exception:
        logger.exception("Email to %s failed", recipient)
        await record(kind, recipient, subject, "failed")


async def send_webhook(event: str, data: dict) -> None:
    """POST the event as JSON to WEBHOOK_URL (does nothing if it is not set)."""
    url = os.getenv("WEBHOOK_URL", "")
    if not url:
        return
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.post(url, json={"event": event, "data": data})
            response.raise_for_status()
        await record("webhook", url, event, "sent")
    except Exception as error:
        logger.warning("Webhook to %s failed: %s", url, error)
        await record("webhook", url, event, "failed")


# ---------- Jobs that the routes schedule ----------
async def notify_welcome(username: str) -> None:
    await email_one("welcome", username, f"Welcome, {username}! Your account is ready.")


async def notify_new_book(book: dict) -> None:
    """Email every normal user, all at the same time, then call the webhook."""
    async with SessionLocal() as db:
        result = await db.execute(select(models.User.username).where(models.User.role == "user"))
        usernames = result.scalars().all()
    subject = f"New book: {book['title']} by {book['author']}"
    await asyncio.gather(*(email_one("new_book", name, subject) for name in usernames))
    await send_webhook("book.created", book)