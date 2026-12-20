"""Re-plans which charities see which open offers (M2 sections 6.4 + 6.5 together).

1. For every open offer, the k-d tree finds compatible charities within
   `radius_km` and keeps the `max_candidates` nearest: these are the only
   edges in the flow network, which keeps it small.
2. Min-cost max-flow shares all open offers among those charities, using each
   charity's free capacity for today (daily capacity minus units claimed).
3. An offer is shown to the charities that receive part of it in the plan.
   If no charity can take it, it is shown to every charity so that food is
   not wasted just because matching found nobody.
"""
import json
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.config import settings
from app.events import Publisher, build_event, publish_safely
from app.flow import assign
from app.kdtree import KDTree, project


def offer_data(o: models.OpenOffer) -> dict:
    return {"offer_id": o.offer_id, "organisation_id": o.organisation_id, "product_id": o.product_id,
            "product_name": o.product_name, "category": o.category, "quantity": o.quantity,
            "expiry_date": o.expiry_date.isoformat(), "pickup_lat": o.pickup_lat, "pickup_lon": o.pickup_lon,
            "status": "AVAILABLE", "version": o.version}


def plan(db: Session, today: date) -> dict[str, list[dict]]:
    """offer id -> [{charity_id, units, km}] for every open, locatable, unexpired offer."""
    offers = [o for o in db.scalars(select(models.OpenOffer))
              if o.pickup_lat is not None and o.pickup_lon is not None and o.expiry_date >= today]
    charities = {c.organisation_id: c for c in db.scalars(select(models.Charity))}
    if not offers:
        return {}
    claimed = {row.charity_id: row.units for row in
               db.scalars(select(models.ClaimedUnits).where(models.ClaimedUnits.day == today))}
    capacities = {cid: max(0, c.daily_capacity - claimed.get(cid, 0)) for cid, c in charities.items()}
    tree = KDTree([(cid, project(c.lat, c.lon)) for cid, c in charities.items()])

    distances: dict[tuple[str, str], float] = {}
    for o in offers:
        nearby = tree.within(project(o.pickup_lat, o.pickup_lon), settings.radius_km)
        compatible = [(km, cid) for km, cid in nearby if o.category in charities[cid].categories.split(",")]
        for km, cid in compatible[:settings.max_candidates]:
            distances[(o.offer_id, cid)] = round(km, 3)

    flows, _, _ = assign({o.offer_id: o.quantity for o in offers}, capacities, distances)
    result: dict[str, list[dict]] = {o.offer_id: [] for o in offers}
    for (offer_id, cid), units in flows.items():
        result[offer_id].append({"charity_id": cid, "units": units, "km": distances[(offer_id, cid)]})
    for entries in result.values():
        entries.sort(key=lambda e: e["km"])
    return result


def rematch(db: Session, publisher: Publisher, today: date | None = None) -> list[str]:
    """Re-plan and publish offer.matched for every offer whose charities changed. Returns those offer ids."""
    today = today or date.today()
    changed = []
    for offer_id, entries in plan(db, today).items():
        offer = db.get(models.OpenOffer, offer_id)
        charity_ids = [e["charity_id"] for e in entries]
        encoded = json.dumps(charity_ids)
        if offer.matched_to == encoded:
            continue
        offer.matched_to = encoded
        changed.append(offer_id)
        publish_safely(publisher, "offer.matched", build_event("offer.matched", {
            **offer_data(offer),
            "charity_ids": charity_ids,       # empty list = nobody fits, so every charity may see it
            "plan": entries,
        }))
    db.commit()
    return changed
