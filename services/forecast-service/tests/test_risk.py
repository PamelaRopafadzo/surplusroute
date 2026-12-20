"""Tests for surplus risk scores and top-k alerts (M2, algorithm 6.2)."""
import random

from fastapi.testclient import TestClient

from app.main import app
from app.risk import expected_demand, is_alert, risk_score, top_k

# M2 section 6.2 worked example: (stock, demand until expiry)
M2_PRODUCTS = {"Bread": (60, 25), "Milk": (40, 38), "Croissant": (50, 12),
               "Yoghurt": (30, 29), "Salad": (25, 8), "Cake": (12, 10)}


def m2_scores():
    return [risk_score(name.lower(), name, stock, demand) for name, (stock, demand) in M2_PRODUCTS.items()]


def test_m2_risk_scores():
    scores = {s.name: s.score for s in m2_scores()}
    assert scores == {"Bread": 0.583, "Milk": 0.05, "Croissant": 0.76,
                      "Yoghurt": 0.033, "Salad": 0.68, "Cake": 0.167}


def test_m2_top_3_alerts():
    assert [s.name for s in top_k(m2_scores(), 3)] == ["Croissant", "Salad", "Bread"]


def test_top_k_matches_full_sort_on_random_data():
    rng = random.Random(42)
    scores = [risk_score(f"p{i}", f"P{i}", rng.randint(1, 100), rng.uniform(0, 120)) for i in range(1000)]
    expected = sorted(scores, key=lambda s: (s.score, s.product_id), reverse=True)[:10]
    assert top_k(scores, 10) == expected


def test_k_larger_than_number_of_products():
    assert len(top_k(m2_scores(), 50)) == 6


def test_zero_stock_has_zero_risk():
    assert risk_score("x", "X", 0, 5).score == 0.0


def test_score_is_between_zero_and_one():
    assert risk_score("a", "A", 10, 0).score == 1.0      # nothing will sell
    assert risk_score("b", "B", 10, 50).score == 0.0     # demand exceeds stock


def test_expected_demand_counts_only_days_before_expiry():
    assert expected_demand([5, 6, 7, 8], 2) == 11
    assert expected_demand([5, 6, 7, 8], 0) == 0


def test_alert_threshold():
    assert is_alert(risk_score("c", "Croissant", 50, 12), 0.3)
    assert not is_alert(risk_score("m", "Milk", 40, 38), 0.3)


def test_risk_preview_endpoint_ranks_products():
    flat = [10.0] * 14
    body = {"top": 2, "products": [
        {"product_id": "a", "name": "Bread", "stock": 40, "days_until_expiry": 2, "daily_sales": flat},
        {"product_id": "b", "name": "Milk", "stock": 18, "days_until_expiry": 2, "daily_sales": flat},
        {"product_id": "c", "name": "Cake", "stock": 25, "days_until_expiry": 1, "daily_sales": flat},
    ]}
    response = TestClient(app).post("/risk/preview", json=body)
    assert response.status_code == 200
    items = response.json()
    assert [i["name"] for i in items] == ["Cake", "Bread"]   # 0.6 and 0.5
    assert all(i["alert"] for i in items)
