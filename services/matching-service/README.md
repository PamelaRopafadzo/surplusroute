# matching-service

Decides which charities should receive each surplus offer (M2, sections 6.4 and 6.5).

It stores each charity's **profile** (location, daily capacity, accepted food) and decides which charities see each offer.

## How matching works

1. `offer.created`, `offer.reduced`, `offer.claimed` and `offer.cancelled` events keep a copy of the open offers and of the units each charity has claimed today.
2. There is one k-d tree per food type. For every open offer a single search finds the 5 nearest charities within 15 km that accept its food (M5; before, a radius search returned almost every charity).
3. Min-cost max-flow shares **all** open offers among them within each charity's free capacity, at the lowest total unit-kilometres.
4. `offer.matched` is published for every offer whose charities changed. If capacity has run out, the offer still goes to the nearest charities that accept that food (planned units 0), so food is never hidden; only if no charity accepts that food at all is it shown to everyone (empty list).

Saving a charity profile also re-matches open offers.

| Method | Path | Who | What |
|---|---|---|---|
| PUT | `/charities/me` | charity coordinator | Create or update own profile |
| GET | `/charities/me` | charity coordinator | Read own profile (404 until set) |
| GET | `/charities` | admin | All charity profiles |

## Algorithms

- `app/flow.py` – min-cost max-flow with successive shortest paths and Dijkstra with potentials (M2 6.5). Since M5 each Dijkstra stops at the sink and edges are kept in flat lists: about 1.9× faster, same results (checked against the old solver on 150 random networks). Reproduces the M2 example (10 vs 18 unit-km for greedy) and matches brute force on small cases.
- `app/kdtree.py` – k-d tree for the K nearest charities or all charities within a radius (M2 6.4). Coordinates are projected to km on a flat grid around Warsaw. Tested on the M2 worked example and against a linear scan on random points.

Locations must be in the Warsaw area, because the k-d tree projects coordinates onto a flat grid around Warsaw.

Run the tests: `pip install -r requirements-dev.txt` then `python -m pytest`.


## Service discovery (M6)

On start-up the service registers itself in Consul (`app/discovery.py`): its address, a health check on `/health` every 5 seconds and its gateway routes as tags. Traefik routes to it only while that check passes, and it removes itself from Consul when it stops. Without `CONSUL_URL` (tests, running on its own) registration is skipped.

## Events that cannot be processed (M5)

If processing an event fails, it is retried once; if it fails again it is moved to the `surplus.dead-letters` queue with the error, instead of being dropped. `python scripts/dead_letters.py` lists them; `--replay` sends them back after a fix.
