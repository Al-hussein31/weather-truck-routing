import pytest

from trips.services.corridor import GRID_BUDGET, build_grid, latitude, mercator
from trips.services.geo import miles_between

SHORT = [(41.88, -87.63), (43.04, -87.9)]
COAST_TO_COAST = [(40.71, -74.0), (39.74, -104.99), (34.05, -118.24)]


def test_mercator_round_trip():
    assert latitude(mercator(41.5)) == pytest.approx(41.5)


@pytest.mark.parametrize("line", [SHORT, COAST_TO_COAST])
def test_the_grid_follows_the_route_within_budget(line):
    grid = build_grid([line])
    assert 0 < len(grid.cells) <= GRID_BUDGET
    spacing = miles_between(grid.center((0, 0)), grid.center((1, 0)))
    for stop in line:
        assert min(miles_between(grid.center(cell), stop) for cell in grid.cells) < spacing
