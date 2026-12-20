"""Reacts to offer events from donation-service."""
from datetime import date

from sqlalchemy.orm import Session

from app import models
from app.events import Publisher
from app.matching import rematch

HANDLED = ("offer.created", "offer.reduced", "offer.claimed", "offer.cancelled")


def handle_event(db: Session, event: dict, publisher: Publisher, today: date | None = None) -> str:
    """Returns what happened, for logging and tests."""
    if event.get("event_type") not in HANDLED:
        return "ignored"
    if db.get(models.ProcessedEvent, event["event_id"]):
        return "duplicate"
    data, today = event["data"], today or date.today()

    if event["event_type"] in ("offer.created", "offer.reduced"):     # reduced: part of it was claimed (M5)
        db.merge(models.OpenOffer(
            offer_id=data["offer_id"], organisation_id=data["organisation_id"], product_id=data["product_id"],
            product_name=data["product_name"], category=data["category"], quantity=data["quantity"],
            expiry_date=date.fromisoformat(data["expiry_date"]), pickup_lat=data.get("pickup_lat"),
            pickup_lon=data.get("pickup_lon"), version=data.get("version", 1)))
    else:
        offer = db.get(models.OpenOffer, data["offer_id"])
        if offer is not None:
            db.delete(offer)
        if event["event_type"] == "offer.claimed" and data.get("claimed_by_org"):
            row = db.get(models.ClaimedUnits, (data["claimed_by_org"], today)) or \
                models.ClaimedUnits(charity_id=data["claimed_by_org"], day=today, units=0)
            row.units += data["quantity"]
            db.add(row)
    db.add(models.ProcessedEvent(event_id=event["event_id"]))
    db.flush()
    changed = rematch(db, publisher, today)
    return f"{event['event_type']}: {len(changed)} offer(s) re-matched"
