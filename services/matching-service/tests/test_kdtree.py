"""k-d tree (M2, 6.4): the M2 worked example and comparison with a linear scan."""
import math
import random

from app.kdtree import KDTree, project

M2_CHARITIES = {"FoodBank Praga": (1.2, 0.8), "Caritas Wola": (-3.5, 1.0), "Soup Kitchen Mokotow": (0.5, -2.1),
                "Shelter Bemowo": (-6.0, 3.0), "Pantry Targowek": (2.8, 3.5)}


def _tree(points):
    return KDTree(list(points.items()))


def _linear(points, target):
    return sorted((math.dist(p, target), key) for key, p in points.items())


def test_m2_worked_example_two_nearest():
    nearest = _tree(M2_CHARITIES).nearest((0, 0), k=2)
    assert [(round(d, 2), name) for d, name in nearest] == [(1.44, "FoodBank Praga"), (2.16, "Soup Kitchen Mokotow")]


def test_m2_worked_example_within_3_km():
    assert [name for _, name in _tree(M2_CHARITIES).within((0, 0), 3.0)] == ["FoodBank Praga", "Soup Kitchen Mokotow"]


def test_matches_linear_scan_on_random_points():
    rng = random.Random(7)
    for _ in range(200):
        points = {f"c{i}": (rng.uniform(-15, 15), rng.uniform(-15, 15)) for i in range(rng.randint(1, 60))}
        target = (rng.uniform(-15, 15), rng.uniform(-15, 15))
        expected = _linear(points, target)
        k = rng.randint(1, 8)
        assert _tree(points).nearest(target, k) == expected[:k]
        r = rng.uniform(0, 10)
        assert _tree(points).within(target, r) == [item for item in expected if item[0] <= r]


def test_k_larger_than_number_of_charities_returns_all():
    assert len(_tree(M2_CHARITIES).nearest((0, 0), k=50)) == 5


def test_empty_tree():
    tree = KDTree([])
    assert tree.nearest((0, 0), 3) == [] and tree.within((0, 0), 5) == []


def test_projection_gives_realistic_warsaw_distances():
    # Palace of Culture to the Royal Castle is about 1.8 km in a straight line
    pkin, castle = project(52.2318, 21.0060), project(52.2478, 21.0141)
    assert 1.7 < math.dist(pkin, castle) < 1.95
    assert project(52.2297, 21.0122) == (0.0, 0.0)


def test_nearest_within_radius_matches_linear_scan():
    r = random.Random(11)
    points = [(str(i), (r.uniform(-15, 15), r.uniform(-15, 15))) for i in range(300)]
    tree = KDTree(points)
    for _ in range(200):
        q = (r.uniform(-15, 15), r.uniform(-15, 15))
        radius, k = r.uniform(0.5, 12), r.randint(1, 8)
        expected = sorted((math.dist(p, q), key) for key, p in points if math.dist(p, q) <= radius)[:k]
        assert tree.nearest(q, k, radius) == expected


def test_nearest_within_radius_can_be_empty():
    tree = KDTree([("a", (10.0, 10.0))])
    assert tree.nearest((0.0, 0.0), 5, 3.0) == []
    assert tree.nearest((0.0, 0.0), 5) == [(math.dist((10, 10), (0, 0)), "a")]
