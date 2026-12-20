"""Surplus risk score and top-k alerts (M2, algorithm 6.2).

For each product:
    expected demand D = forecast sales from today until the expiry date
    expected surplus  = max(0, stock - D)
    risk score        = expected surplus / stock          (0 = safe, 1 = nothing will sell)

The dashboard shows only the k riskiest products. Instead of sorting all p
products (O(p log p)), one pass keeps a min-heap of size k: a new score
replaces the smallest score in the heap only if it is larger.

Time:  O(1) per score, O(p log k) for the top-k list.   Space: O(k).
Correctness: the heap invariant keeps the smallest of the k largest scores
seen so far at the root, so after the scan the heap holds exactly the k
largest scores.
"""
import heapq
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class RiskScore:
    product_id: str
    name: str
    stock: int
    expected_demand: float
    expected_surplus: float
    score: float


def expected_demand(daily_forecast: list[float], days_until_expiry: int) -> float:
    """Sum of forecast sales for the days left before expiry (today counts as day 1)."""
    if days_until_expiry <= 0:
        return 0.0
    return sum(daily_forecast[:days_until_expiry])


def risk_score(product_id: str, name: str, stock: int, demand: float) -> RiskScore:
    if stock <= 0:
        return RiskScore(product_id, name, max(stock, 0), round(demand, 2), 0.0, 0.0)
    surplus = max(0.0, stock - demand)
    score = min(1.0, max(0.0, surplus / stock))
    return RiskScore(product_id, name, stock, round(demand, 2), round(surplus, 2), round(score, 3))


def top_k(scores: list[RiskScore], k: int) -> list[RiskScore]:
    """The k highest scores, highest first, using a min-heap of size k."""
    if k <= 0:
        return []
    heap: list[tuple[float, str, RiskScore]] = []
    for item in scores:
        entry = (item.score, item.product_id, item)   # product_id breaks ties deterministically
        if len(heap) < k:
            heapq.heappush(heap, entry)
        elif entry[:2] > heap[0][:2]:
            heapq.heapreplace(heap, entry)
    return [entry[2] for entry in sorted(heap, key=lambda e: e[:2], reverse=True)]


def is_alert(item: RiskScore, threshold: float) -> bool:
    return item.score >= threshold and not math.isclose(item.expected_surplus, 0.0)
