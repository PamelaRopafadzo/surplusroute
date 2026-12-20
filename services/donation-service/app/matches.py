"""Visibility rules that depend on matching (M4)."""
from sqlalchemy.orm import Session

from app import models


def matched_charities(db: Session, offer_id: str) -> list[str] | None:
    """None or [] = visible to every charity; otherwise only these charities."""
    row = db.get(models.OfferMatch, offer_id)
    if row is None or not row.charity_ids:
        return None
    return row.charity_ids.split(",")


def visible_to_charity(db: Session, offer: models.Offer, charity_id: str) -> bool:
    if offer.claimed_by_org == charity_id:
        return True
    if offer.status != "AVAILABLE":
        return False
    matched = matched_charities(db, offer.id)
    return matched is None or charity_id in matched


def handle_offer_matched(db: Session, event: dict) -> str:
    if db.get(models.ProcessedEvent, event["event_id"]):
        return "duplicate"
    data = event["data"]
    row = db.get(models.OfferMatch, data["offer_id"]) or models.OfferMatch(offer_id=data["offer_id"])
    row.charity_ids = ",".join(data.get("charity_ids", []))
    db.add(row)
    db.add(models.ProcessedEvent(event_id=event["event_id"]))
    db.commit()
    return f"offer {data['offer_id']} matched to {len(data.get('charity_ids', []))} charities"
