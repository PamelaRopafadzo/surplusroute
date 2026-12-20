"""Donated food leaves the shelf: pickup.completed from donation-service becomes a DONATION stock event.

This closes the loop from M3: once a charity has collected the surplus, the
store's stock goes down, forecast-service recalculates, and the alert clears.
"""
from sqlalchemy.orm import Session

from app import models, outbox
from app.events import Publisher, build_event
from app.stock import current_stock, maybe_snapshot


def handle_pickup_completed(db: Session, event: dict, publisher: Publisher) -> str:
    if event.get("event_type") != "pickup.completed":
        return "ignored"
    if db.get(models.ProcessedEvent, event["event_id"]):
        return "duplicate"
    data = event["data"]
    product = db.get(models.Product, data.get("product_id"))
    if product is None or product.organisation_id != data.get("organisation_id"):
        db.add(models.ProcessedEvent(event_id=event["event_id"]))
        db.commit()
        return "unknown product: nothing to record"
    on_shelf = current_stock(db, product.id).stock
    donated = min(int(data["quantity"]), on_shelf)       # never below zero, even if counts were off
    db.add(models.ProcessedEvent(event_id=event["event_id"]))
    if donated <= 0:
        db.commit()
        return "nothing left on the shelf"
    stock_event = models.StockEvent(product_id=product.id, organisation_id=product.organisation_id,
                                    type="DONATION", quantity=-donated, recorded_by="donation-service")
    db.add(stock_event)
    db.flush()
    outbox.add(db, "stock.updated", build_event("stock.updated", {
        "organisation_id": product.organisation_id, "product_id": product.id, "product_name": product.name,
        "category": product.category, "stock_event_id": stock_event.id, "type": "DONATION",
        "quantity": -donated, "expiry_date": None, "current_stock": current_stock(db, product.id).stock,
    }))
    db.commit()
    maybe_snapshot(db, product.id)
    outbox.relay(db, publisher)
    return f"{product.name}: {donated} donated"
