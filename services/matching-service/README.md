# matching-service

Decides which charities should receive each surplus offer (M2, sections 6.4 and 6.5).

It stores each charity's **profile** (location, daily capacity, accepted food) and decides which charities see each offer.

## How matching works

1. `offer.created`, `offer.claimed` and `offer.cancelled` events keep a copy of the open offers and of the units each charity has claimed today.
2. For every open offer the k-d tree finds compatible charities within 15 km and keeps the 5 nearest.
3. Min-cost max-flow shares **all** open offers among them within each charity's free capacity, at the lowest total unit-kilometres.
4. `offer.matched` is published for every offer whose charities changed. If capacity has run out, the offer still goes to the nearest charities that accept that food (planned units 0), so food is never hidden; only if no charity accepts that food at all is it shown to everyone (empty list).

Saving a charity profile also re-matches open offers.

| Method | Path | Who | What |
|---|---|---|---|
| PUT | `/charities/me` | charity coordinator | Create or update own profile |
| GET | `/charities/me` | charity coordinator | Read own profile (404 until set) |
| GET | `/charities` | admin | All charity profiles |

## Algorithms

- `app/flow.py` – min-cost max-flow with successive shortest paths and Dijkstra with potentials (M2 6.5). Reproduces the M2 example (10 vs 18 unit-km for greedy) and matches brute force on small cases.
- `app/kdtree.py` – k-d tree for the K nearest charities or all charities within a radius (M2 6.4). Coordinates are projected to km on a flat grid around Warsaw. Tested on the M2 worked example and against a linear scan on random points.

Locations must be in the Warsaw area, because the k-d tree projects coordinates onto a flat grid around Warsaw.

Run the tests: `pip install -r requirements-dev.txt` then `python -m pytest`.
