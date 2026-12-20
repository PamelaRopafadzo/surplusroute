"""Current stock from the append-only event log (M2, algorithm 6.3).

Stock is never stored as a mutable column. It is the sum of all event
quantities (+ for STOCK_IN, - for SALE and WASTE). To keep reads fast, a
snapshot of the running total is saved every SNAPSHOT_EVERY events, and a
read only replays the events recorded after the last snapshot.

Time:  O(e), where e = events since the last snapshot (at most SNAPSHOT_EVERY).
Space: O(1) per product read.
Correctness: addition is associative, so
    snapshot_total + sum(events after snapshot) == sum(all events).
"""
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import models

SNAPSHOT_EVERY = 100


def replay(quantities: Iterable[int], start: int = 0) -> int:
    """Fold a sequence of signed quantities into a total, in one pass."""
    total = start
    for quantity in quantities:
        total += quantity
    return total


@dataclass
class StockReading:
    stock: int
    events_replayed: int
    snapshot_event_id: int


def current_stock(db: Session, product_id: str) -> StockReading:
    snapshot = db.get(models.StockSnapshot, product_id)
    base = snapshot.stock if snapshot else 0
    after = snapshot.last_event_id if snapshot else 0
    quantities = list(db.scalars(
        select(models.StockEvent.quantity)
        .where(models.StockEvent.product_id == product_id, models.StockEvent.id > after)
        .order_by(models.StockEvent.id)
    ))
    return StockReading(stock=replay(quantities, start=base), events_replayed=len(quantities),
                        snapshot_event_id=after)


def maybe_snapshot(db: Session, product_id: str) -> bool:
    """Save a new snapshot once SNAPSHOT_EVERY events have built up since the last one."""
    snapshot = db.get(models.StockSnapshot, product_id)
    after = snapshot.last_event_id if snapshot else 0
    pending = db.scalar(select(func.count()).select_from(models.StockEvent)
                        .where(models.StockEvent.product_id == product_id, models.StockEvent.id > after)) or 0
    if pending < SNAPSHOT_EVERY:
        return False
    reading = current_stock(db, product_id)
    last_id = db.scalar(select(func.max(models.StockEvent.id))
                        .where(models.StockEvent.product_id == product_id)) or 0
    if snapshot is None:
        db.add(models.StockSnapshot(product_id=product_id, stock=reading.stock, last_event_id=last_id))
    else:
        snapshot.stock, snapshot.last_event_id = reading.stock, last_id
    db.commit()
    return True
