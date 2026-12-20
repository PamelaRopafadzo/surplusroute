"""Re-plans which charities see which open offers (M2 sections 6.4 + 6.5 together).

1. There is one k-d tree per food type, holding only the charities that
   accept it. For every open offer, a single "k nearest within the radius"
   search in its food type's tree finds the `max_candidates` nearest
   charities within `radius_km`: these are the only edges in the flow
   network, which keeps it small. (Until M5 one tree held every charity and
   a radius search returned nearly all of them before filtering by food type.)
2. Min-cost max-flow shares all open offers among those charities, using each
   charity's free capacity for today (daily capacity minus units claimed).
3. An offer is shown to the charities that receive part of it in the plan.
   If capacity runs out, it is shown to the nearest charities that accept that
   food anyway (first within the radius, otherwise anywhere), so that food is
   never hidden. Only if no charity accepts that food is it shown to everyone.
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


def trees_by_category(charities: dict[str, models.Charity]) -> dict[str, KDTree]:
    """One k-d tree per food type, each holding only the charities that accept it."""
    points: dict[str, list[tuple[str, tuple[float, float]]]] = {}
    for cid, c in charities.items():
        for category in filter(None, c.categories.split(",")):
            points.setdefault(category, []).append((cid, project(c.lat, c.lon)))
    return {category: KDTree(items) for category, items in points.items()}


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
    trees = trees_by_category(charities)

    distances: dict[tuple[str, str], float] = {}
    fallback: dict[str, list[tuple[float, str]]] = {}
    for o in offers:
        tree = trees.get(o.category)
        if tree is None:              # no charity accepts this food
            fallback[o.offer_id] = []
            continue
        assert o.pickup_lat is not None and o.pickup_lon is not None     # filtered above
        here = project(o.pickup_lat, o.pickup_lon)
        nearby = tree.nearest(here, settings.max_candidates, settings.radius_km)
        for km, cid in nearby:
            distances[(o.offer_id, cid)] = round(km, 3)
        # nobody nearby takes this food: the nearest ones that do, at any distance
        fallback[o.offer_id] = nearby or tree.nearest(here, settings.max_candidates)

    flows, _, _ = assign({o.offer_id: o.quantity for o in offers}, capacities, distances)
    result: dict[str, list[dict]] = {o.offer_id: [] for o in offers}
    for (offer_id, cid), units in flows.items():
        result[offer_id].append({"charity_id": cid, "units": units, "km": distances[(offer_id, cid)]})
    for offer_id, entries in result.items():
        if not entries:               # no capacity left (or too far): still show it to charities that accept it
            entries.extend({"charity_id": cid, "units": 0, "km": round(km, 3)} for km, cid in fallback[offer_id])
        entries.sort(key=lambda e: e["km"])
    return result


def rematch(db: Session, publisher: Publisher, today: date | None = None) -> list[str]:
    """Re-plan and publish offer.matched for every offer whose charities changed. Returns those offer ids."""
    today = today or date.today()
    changed = []
    for offer_id, entries in plan(db, today).items():
        offer = db.get(models.OpenOffer, offer_id)
        if offer is None:
            continue
        charity_ids = [e["charity_id"] for e in entries]
        # republish when the charities change, and when the offer itself changed (e.g. part was claimed)
        encoded = json.dumps([charity_ids, offer.version, offer.quantity])
        if offer.matched_to == encoded:
            continue
        offer.matched_to = encoded
        changed.append(offer_id)
        publish_safely(publisher, "offer.matched", build_event("offer.matched", {
            **offer_data(offer),
            "charity_ids": charity_ids,       # empty only if no charity accepts this food: then everyone sees it
            "plan": entries,
        }))
    db.commit()
    return changed
