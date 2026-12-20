"""How long until a change shows on someone's screen (M1: within 2 seconds).

Each sample opens the same WebSocket the dashboards use and measures from the
HTTP request to the moment the event arrives at the other user's browser:

  offer -> charity  store publishes an offer; matched charity receives offer.matched
                    (donation -> outbox -> RabbitMQ -> matching -> RabbitMQ -> notification)
  claim -> store    charity claims; the store receives offer.claimed
  claim -> route    charity claims; the charity receives its new pickup route (routing-service,
                    including travel times on the road network)
  pickup -> store   charity confirms the pickup; the store receives pickup.completed

Results are printed and saved to benchmarks/results/latency-<label>.csv
(label from SURPLUSROUTE_RESULTS_LABEL, default "latest").
"""
import asyncio
import json
import os
import statistics
import time
from pathlib import Path

import pytest
import websockets

from tests.integration.conftest import API, WS, make_offer, visible_to, wait_until

SAMPLES = int(os.environ.get("SURPLUSROUTE_LATENCY_SAMPLES", "20"))
TARGET_S = 2.0
RESULTS = Path(__file__).resolve().parents[2] / "benchmarks" / "results"


async def _receive(ws, event_type: str, key: str, value: str, timeout: float = 10.0) -> float:
    """Waits for the event; returns the time it arrived (perf_counter)."""
    deadline = time.perf_counter() + timeout
    while True:
        message = json.loads(await asyncio.wait_for(ws.recv(), max(0.01, deadline - time.perf_counter())))
        if message.get("event_type") == event_type and message.get("data", {}).get(key) == value:
            return time.perf_counter()


def _summary(name: str, samples: list[float]) -> dict:
    ordered = sorted(samples)
    p95 = ordered[max(0, round(0.95 * len(ordered)) - 1)]
    return {"measurement": name, "samples": len(samples), "median_s": round(statistics.median(samples), 3),
            "p95_s": round(p95, 3), "max_s": round(max(samples), 3)}


def _save(rows: list[dict]) -> None:
    RESULTS.mkdir(exist_ok=True)
    label = os.environ.get("SURPLUSROUTE_RESULTS_LABEL", "latest")
    with (RESULTS / f"latency-{label}.csv").open("w", encoding="utf-8") as f:
        f.write(f"# latency through {API}\nmeasurement,samples,median_s,p95_s,max_s\n")
        for r in rows:
            f.write(f"{r['measurement']},{r['samples']},{r['median_s']},{r['p95_s']},{r['max_s']}\n")
    for r in rows:
        print(f"\n{r['measurement']:<18} median {r['median_s']:.3f} s  p95 {r['p95_s']:.3f} s  max {r['max_s']:.3f} s"
              f"  ({r['samples']} samples)", end="")


def test_events_reach_the_other_user_within_two_seconds(api, store, charity, product, place):
    async def measure():
        offer_times, claim_times, route_times, pickup_times = [], [], [], []
        async with websockets.connect(f"{WS}?token={charity['token']}") as charity_ws, \
                websockets.connect(f"{WS}?token={store['token']}") as store_ws:
            await charity_ws.recv()                     # "connected"
            await store_ws.recv()
            for _ in range(SAMPLES):
                start = time.perf_counter()
                offer = await asyncio.to_thread(make_offer, api, store, product, place, 1)
                arrived = await _receive(charity_ws, "offer.matched", "offer_id", offer["id"])
                offer_times.append(arrived - start)

                seen = await asyncio.to_thread(lambda: wait_until(lambda: visible_to(api, charity, offer["id"]), 5))
                start = time.perf_counter()
                await asyncio.to_thread(api.ok, "POST", f"/offers/{offer['id']}/claim",
                                        {"version": seen["version"]}, charity["token"])
                arrived = await _receive(store_ws, "offer.claimed", "offer_id", offer["id"])
                claim_times.append(arrived - start)
                arrived = await _receive(charity_ws, "route.planned", "charity_id", charity["org"])
                route_times.append(arrived - start)

                start = time.perf_counter()
                await asyncio.to_thread(api.ok, "POST", f"/offers/{offer['id']}/complete", None, charity["token"])
                arrived = await _receive(store_ws, "pickup.completed", "offer_id", offer["id"])
                pickup_times.append(arrived - start)
        return offer_times, claim_times, route_times, pickup_times

    offer_times, claim_times, route_times, pickup_times = asyncio.run(measure())
    rows = [_summary("offer -> charity", offer_times), _summary("claim -> store", claim_times),
            _summary("claim -> route", route_times), _summary("pickup -> store", pickup_times)]
    _save(rows)
    for row in rows:
        assert row["p95_s"] < TARGET_S, f"{row['measurement']}: 95% of updates should arrive within {TARGET_S} s"
