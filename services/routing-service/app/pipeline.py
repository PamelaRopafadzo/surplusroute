"""Plans a charity's pickup route whenever its claimed offers or its location change."""
import json
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models
from app.cache import MatrixCache
from app.events import Publisher, build_event, publish_safely
from app.tsp import plan_route

WARSAW = ZoneInfo("Europe/Warsaw")
HANDLED = ("charity.updated", "offer.claimed", "offer.cancelled", "pickup.completed")


def minutes_until_end_of(day: date, now: datetime) -> float:
    """Food is collectable until the end of its expiry day (23:59 Warsaw time)."""
    deadline = datetime.combine(day, time(23, 59), tzinfo=WARSAW)
    return (deadline - now).total_seconds() / 60


def plan_for(db: Session, charity_id: str, network, cache: MatrixCache, now: datetime) -> dict | None:
    """The best route for this charity's open pickups, or None if there is nothing to plan."""
    from app.main import travel_matrix          # avoids a circular import

    home = db.get(models.CharityLocation, charity_id)
    pickups = list(db.scalars(select(models.Pickup).where(models.Pickup.charity_id == charity_id)
                              .order_by(models.Pickup.offer_id)))
    if home is None or not pickups:
        return None
    points = [(home.lat, home.lon)] + [(p.lat, p.lon) for p in pickups]
    minutes, paths, _ = travel_matrix(points, network, cache)
    deadlines = {i + 1: minutes_until_end_of(p.expiry_date, now) for i, p in enumerate(pickups)}
    route = plan_route(minutes, deadlines)
    stops = []
    for position, stop in enumerate(route.order[1:-1], start=1):
        p = pickups[stop - 1]
        stops.append({"offer_id": p.offer_id, "product_name": p.product_name, "quantity": p.quantity,
                      "lat": p.lat, "lon": p.lon, "arrive_minute": route.arrivals[position],
                      "deadline_minute": round(deadlines[stop], 1),
                      "late": route.arrivals[position] > deadlines[stop]})
    path: list[list[float]] = []
    for a, b in zip(route.order, route.order[1:]):
        segment = paths[a][b]
        path.extend(segment if not path else segment[1:])
    return {"charity_id": charity_id, "charity_name": home.name, "start": [home.lat, home.lon],
            "total_minutes": route.minutes, "feasible": route.feasible, "method": route.method,
            "travel_times": network.mode, "stops": stops, "path": path}


def replan(db: Session, charity_id: str, network, cache: MatrixCache, publisher: Publisher,
           now: datetime | None = None) -> dict | None:
    route = plan_for(db, charity_id, network, cache, now or datetime.now(WARSAW))
    stored = db.get(models.PlannedRoute, charity_id)
    if route is None:
        if stored is not None:
            db.delete(stored)
    else:
        stored = stored or models.PlannedRoute(charity_id=charity_id)
        stored.route_json = json.dumps(route)
        db.add(stored)
    db.commit()
    publish_safely(publisher, "route.planned", build_event("route.planned", route or
                                                            {"charity_id": charity_id, "stops": [], "path": []}))
    return route


def handle_event(db: Session, event: dict, network, cache: MatrixCache, publisher: Publisher,
                 now: datetime | None = None) -> str:
    if event.get("event_type") not in HANDLED:
        return "ignored"
    if db.get(models.ProcessedEvent, event["event_id"]):
        return "duplicate"
    data, kind = event["data"], event["event_type"]

    if kind == "charity.updated":
        charity_id = data["organisation_id"]
        db.merge(models.CharityLocation(charity_id=charity_id, name=data["name"], lat=data["lat"], lon=data["lon"]))
    elif kind == "offer.claimed":
        charity_id = data["claimed_by_org"]
        if data.get("pickup_lat") is not None and data.get("pickup_lon") is not None:
            db.merge(models.Pickup(offer_id=data["offer_id"], charity_id=charity_id,
                                   product_name=data["product_name"], quantity=data["quantity"],
                                   lat=data["pickup_lat"], lon=data["pickup_lon"],
                                   expiry_date=date.fromisoformat(data["expiry_date"])))
    else:                                            # offer.cancelled or pickup.completed
        pickup = db.get(models.Pickup, data["offer_id"])
        if pickup is None:
            db.add(models.ProcessedEvent(event_id=event["event_id"]))
            db.commit()
            return f"{kind}: no pickup to remove"
        charity_id = pickup.charity_id
        db.delete(pickup)
    db.add(models.ProcessedEvent(event_id=event["event_id"]))
    db.flush()
    route = replan(db, charity_id, network, cache, publisher, now)
    return f"{kind}: route for {charity_id} has {len(route['stops']) if route else 0} stop(s)"
