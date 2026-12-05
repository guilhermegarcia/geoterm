from geoterm.grid import COLS, ROWS, Cell, distance_km, parse, partial, score, speed_factor
from geoterm.store import levels


def test_parse_both_orders_and_bounds():
    assert parse("a23") == parse("23A") == Cell(0, 22)
    assert parse("z50") == Cell(ROWS - 1, COLS - 1)
    assert parse("a51") is None and parse("a0") is None and parse("a") is None


def test_partial_highlights():
    assert partial("c") == (2, None)
    assert partial("c2") == (2, 1)
    assert partial("24") == (None, 23)


def test_cell_round_trip():
    for r in range(ROWS):
        for c in range(COLS):
            assert Cell.of(*Cell(r, c).centre) == Cell(r, c)


def test_known_places():
    assert Cell.of(48.8566, 2.3522).label == "G26"  # Paris
    assert Cell.of(-33.87, 151.21).label == "V47"  # Sydney


def test_scoring_matches_web_game():
    assert score(0, 0) == 1000
    assert score(2500, 3) == 500
    assert score(6000, 1) == 0
    assert speed_factor(20) == 0.8


def test_distance():
    assert abs(distance_km((48.8566, 2.3522), (51.5074, -0.1278)) - 344) < 5
    assert abs(distance_km((0, 179), (0, -179)) - 222) < 2  # across the antimeridian


def test_levels_shape():
    lv = levels()
    assert [l.number for l in lv] == list(range(1, 11))
    assert all(len(l.places) >= 10 for l in lv)
