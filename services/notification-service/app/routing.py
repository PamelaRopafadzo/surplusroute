"""Who should receive which live update.

The rules mirror the access rules of the other services, so a WebSocket can
never show a user something the REST APIs would hide from them.
"""
from dataclasses import dataclass

FORWARDED_EVENTS = ("surplus.detected", "surplus.cleared", "offer.created", "offer.matched", "offer.claimed",
                    "offer.cancelled", "pickup.completed", "route.planned", "risk.updated")
ADMIN_FEED = tuple(e for e in FORWARDED_EVENTS if e != "risk.updated")   # too frequent for the live feed


@dataclass(frozen=True)
class Subscriber:
    user_id: str
    role: str
    organisation_id: str


def should_receive(event: dict, user: Subscriber) -> bool:
    data = event.get("data", {})
    event_type = event.get("event_type")
    store = data.get("organisation_id")
    is_charity = user.role == "charity_coordinator"

    if user.role == "admin":                         # platform admin: live feed of the whole network
        return event_type in ADMIN_FEED

    if event_type in ("surplus.detected", "surplus.cleared", "risk.updated"):   # only the store's own staff
        return not is_charity and user.organisation_id == store
    if event_type == "offer.created":                # store staff only; charities get the pin with offer.matched
        return not is_charity and user.organisation_id == store
    if event_type == "offer.matched":                # store + the charities matching chose (M4)
        matched = data.get("charity_ids") or []
        if is_charity:
            return not matched or user.organisation_id in matched     # nobody fits: every charity sees it
        return user.organisation_id == store
    if event_type in ("offer.claimed", "offer.cancelled"):   # store + every charity (pin disappears)
        return is_charity or user.organisation_id == store
    if event_type == "route.planned":                # only the charity whose route it is
        return user.organisation_id == data.get("charity_id")
    if event_type == "pickup.completed":             # store + the charity that collected
        return user.organisation_id in (store, data.get("claimed_by_org"))
    return False
