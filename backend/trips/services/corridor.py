"""The 48-hour weather grid that the heatmap is drawn from.

The whole grid is fetched once. The browser then redraws it for any moment
without another request, which is what keeps the slider smooth.
"""

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from .geo import MILES_PER_DEGREE, Point, miles_between
from .weather import Forecast, floor_hour, forecasts

GRID_BUDGET = 170
FINEST_SPACING_MI = 10
REACH = 1.5  # how far the heatmap spreads from a route, in grid steps
FRAMES = 51  # 48 hours from any minute of the first hour, plus one to blend into


@dataclass(frozen=True)
class Grid:
    """A square grid in Web Mercator, so the browser can stretch it as an image."""

    west: float
    north: float  # Mercator y, in degrees
    step: float  # degrees
    columns: int
    rows: int
    cells: list[tuple[int, int]]  # (row, column) of the cells near a route

    def center(self, cell: tuple[int, int]) -> Point:
        row, column = cell
        return (
            round(latitude(self.north - row * self.step), 3),
            round(self.west + column * self.step, 3),
        )


def mercator(lat: float) -> float:
    return math.degrees(math.asinh(math.tan(math.radians(lat))))


def latitude(y: float) -> float:
    return math.degrees(math.atan(math.sinh(math.radians(y))))


def build_grid(lines: list[list[Point]], budget: int = GRID_BUDGET) -> Grid:
    """The finest grid along the routes that stays within the budget."""
    spacing = float(FINEST_SPACING_MI)
    while len((grid := _grid(lines, spacing)).cells) > budget:
        spacing *= 1.12
    return grid


def _grid(lines: list[list[Point]], spacing: float) -> Grid:
    points = [point for line in lines for point in _walk(line, spacing / 2)]
    lats, lngs = [p[0] for p in points], [p[1] for p in points]
    middle = math.radians((min(lats) + max(lats)) / 2)
    step = spacing / (MILES_PER_DEGREE * math.cos(middle))
    margin = math.ceil(REACH) * step
    west, north = min(lngs) - margin, mercator(max(lats)) + margin
    cells = set()
    for lat, lng in points:
        row, column = (north - mercator(lat)) / step, (lng - west) / step
        for r in range(math.ceil(row - REACH), math.floor(row + REACH) + 1):
            for c in range(math.ceil(column - REACH), math.floor(column + REACH) + 1):
                if math.hypot(r - row, c - column) <= REACH:
                    cells.add((r, c))
    return Grid(
        west=west,
        north=north,
        step=step,
        columns=max(c for _, c in cells) + 1,
        rows=max(r for r, _ in cells) + 1,
        cells=sorted(cells),
    )


def _walk(line: list[Point], every: float):
    """Points along a line with no gap longer than `every` miles."""
    yield line[0]
    for a, b in zip(line, line[1:], strict=False):
        pieces = math.ceil(miles_between(a, b) / every) or 1
        for i in range(1, pieces + 1):
            yield a[0] + (b[0] - a[0]) * i / pieces, a[1] + (b[1] - a[1]) * i / pieces


def corridor_forecast(
    lines: list[list[Point]], departure: datetime
) -> tuple[Grid, datetime, list[Forecast]]:
    grid = build_grid(lines)
    start = floor_hour(departure.astimezone(UTC))
    centers = [grid.center(cell) for cell in grid.cells]
    outlook = forecasts(centers, start, start + timedelta(hours=FRAMES - 1))
    return grid, start, [outlook[center] for center in centers]
