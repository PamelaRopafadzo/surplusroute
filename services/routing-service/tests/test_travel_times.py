"""Travel-time matrices: road network, Redis cache, failures and the straight-line fallback."""
from pathlib import Path

from app.cache import MatrixCache
from app.graph import StraightLine, load_network
from app.main import travel_matrix
from tests.conftest import GRID_NODES, DownRedis, DictRedis, make_token

CORNER, OPPOSITE = GRID_NODES[0], GRID_NODES[8]


def test_points_snap_to_nearest_road_node(grid):
    assert grid.snap(52.2301, 21.0001) == 0
    assert grid.snap(52.2425, 21.0205) == 8


def test_matrix_uses_the_fast_streets(grid):
    minutes, paths = grid.matrix([CORNER, OPPOSITE])
    assert minutes == [[0, 4], [4, 0]]            # 4 blocks at 1 minute, avoiding the slow top street
    assert paths[0][1][0] == CORNER and paths[0][1][-1] == OPPOSITE
    assert len(paths[0][1]) == 5


def test_endpoint_returns_matrix_and_then_uses_the_cache(client):
    body = {"points": [{"lat": CORNER[0], "lon": CORNER[1]}, {"lat": OPPOSITE[0], "lon": OPPOSITE[1]}]}
    first = client.post("/travel-times", json=body, headers=make_token()).json()
    second = client.post("/travel-times", json=body, headers=make_token()).json()
    assert first["minutes"] == [[0, 4], [4, 0]] and first["mode"] == "road network"
    assert (first["cached"], second["cached"]) == (False, True)


def test_works_when_redis_is_down(grid):
    minutes, _, cached = travel_matrix([CORNER, OPPOSITE], grid, MatrixCache(DownRedis()))
    assert minutes == [[0, 4], [4, 0]] and cached is False


def test_points_outside_warsaw_are_rejected(client):
    body = {"points": [{"lat": 50.06, "lon": 19.94}, {"lat": CORNER[0], "lon": CORNER[1]}]}
    assert client.post("/travel-times", json=body, headers=make_token()).status_code == 422


def test_needs_a_token(client):
    assert client.post("/travel-times", json={"points": []}).status_code == 401


def test_without_the_road_file_straight_line_estimates_are_used(tmp_path: Path):
    network = load_network(tmp_path / "missing.json.gz")
    assert isinstance(network, StraightLine)
    minutes, _ = network.matrix([(52.2297, 21.0122), (52.2510, 21.0450)])     # centre to Praga, ~3.3 km
    assert 9 < minutes[0][1] < 11                                              # 3.3 km x 1.3 at 25 km/h


def test_health_reports_which_travel_times_are_used(client):
    assert client.get("/health").json()["travel_times"] == "road network"
