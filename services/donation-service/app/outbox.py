"""Transactional outbox (M4): events survive a RabbitMQ outage.

An event is saved in the same database transaction as the change it
describes, so either both are stored or neither is. A relay then publishes
waiting events in order and marks them as sent. If RabbitMQ is down the event
stays in the table and the background relay tries again every few seconds,
so nothing is lost (at-least-once delivery; consumers ignore duplicates by event_id).
"""
import json
import logging
import threading
from datetime import datetime, timezone

from sqlalchemy import DateTime, Integer, String, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.db import Base

log = logging.getLogger(__name__)
RETRY_SECONDS = 3


class OutboxEvent(Base):
    __tablename__ = "outbox"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    routing_key: Mapped[str] = mapped_column(String(100))
    payload: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)


def add(db: Session, routing_key: str, event: dict) -> None:
    """Queue an event inside the caller's transaction; it is stored when the caller commits."""
    db.add(OutboxEvent(routing_key=routing_key, payload=json.dumps(event)))


def relay(db: Session, publisher, limit: int = 100) -> int:
    """Publish waiting events oldest first. Stops at the first failure to keep the order. Returns events sent."""
    sent = 0
    waiting = db.scalars(select(OutboxEvent).where(OutboxEvent.sent_at.is_(None))
                         .order_by(OutboxEvent.id).limit(limit)).all()
    for row in waiting:
        try:
            publisher.publish(row.routing_key, json.loads(row.payload))
        except Exception as exc:
            row.attempts += 1
            row.last_error = str(exc)[:500]
            db.commit()
            log.warning("RabbitMQ unavailable, %s kept in the outbox: %s", row.routing_key, exc)
            break
        row.sent_at, row.attempts = datetime.now(timezone.utc), row.attempts + 1
        db.commit()
        sent += 1
    return sent


def pending(db: Session) -> int:
    return len(db.scalars(select(OutboxEvent.id).where(OutboxEvent.sent_at.is_(None))).all())


def start_relay(session_factory, publisher_factory) -> tuple[threading.Thread, threading.Event]:
    """Background thread that keeps retrying waiting events."""
    stop = threading.Event()

    def loop():
        while not stop.wait(RETRY_SECONDS):
            db = session_factory()
            try:
                relay(db, publisher_factory())
            except Exception:
                log.exception("Outbox relay failed; will retry")
                db.rollback()
            finally:
                db.close()

    thread = threading.Thread(target=loop, daemon=True, name="outbox-relay")
    thread.start()
    return thread, stop
