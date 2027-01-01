"""Turns a trip request into scored routes and one recommendation."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import tzfpy

from trips.errors import TripError

from .geo import Point
from .risk import Assessment, Risk, Weather, assess
from .routing import Route, find_routes
from .weather import HORIZON, cell_size_for, forecasts, snap

# Leaves room for the heatmap inside Open-Meteo's 600 points a minute.
FORECAST_BUDGET = 380
LATEST_DEPARTURE = timedelta(days=12)


@dataclass(frozen=True)
class Checkpoint:
    mile: float
    point: Point
    seconds: float
    eta: datetime  # in the local time of the checkpoint
    covers_miles: float
    weather: Weather
    assessment: Assessment


@dataclass(frozen=True)
class ScoredRoute:
    route: Route
    checkpoints: list[Checkpoint]

    @property
    def miles_by_risk(self) -> dict[Risk, float]:
        totals = dict.fromkeys(Risk, 0.0)
        for checkpoint in self.checkpoints:
            totals[checkpoint.assessment.risk] += checkpoint.covers_miles
        return totals

    @property
    def average_risk(self) -> float:
        """Average level per mile: 0 is all Low, 4 is all No Travel."""
        return sum(risk * miles for risk, miles in self.miles_by_risk.items()) / self.route.length

    @property
    def worst_risk(self) -> Risk:
        return max(checkpoint.assessment.risk for checkpoint in self.checkpoints)

    @property
    def rank(self) -> tuple[int, int, int, float, float]:
        """The brief's order of preference, smallest is best.

        No Travel miles come first because those roads are not an option at all.
        Miles are rounded to whole miles and risk to 0.1, so a difference nobody
        would notice can't outweigh a much shorter drive.
        """
        miles = self.miles_by_risk
        return (
            round(miles[Risk.NO_TRAVEL]),
            round(miles[Risk.SEVERE]),
            round(miles[Risk.HIGH]),
            round(self.average_risk, 1),
            self.route.duration,
        )


@dataclass(frozen=True)
class Plan:
    departure: datetime
    routes: list[ScoredRoute]  # best first
    weather_cell_degrees: float

    @property
    def safe(self) -> bool:
        return self.routes[0].miles_by_risk[Risk.NO_TRAVEL] == 0


def timezone_at(point: Point) -> ZoneInfo:
    return ZoneInfo(tzfpy.get_tz(point[1], point[0]) or "UTC")


def plan_trip(
    origin: Point,
    destination: Point,
    departure_local: datetime,
    load_lb: float,
    interval_miles: int,
    now: datetime | None = None,
) -> Plan:
    departure = departure_local.replace(tzinfo=timezone_at(origin))
    _check_departure(departure, now or datetime.now(UTC))
    routes = find_routes(origin, destination, load_lb)
    last_arrival = departure.astimezone(UTC) + timedelta(seconds=max(r.duration for r in routes))
    if last_arrival > (now or datetime.now(UTC)) + HORIZON:
        raise TripError("This trip ends after the weather forecast does. Choose an earlier date.")

    stops = {id(route): checkpoint_miles(route.length, interval_miles) for route in routes}
    positions = [route.at_mile(mile)[0] for route in routes for mile in stops[id(route)]]
    cell = cell_size_for(positions, FORECAST_BUDGET)
    start = departure.astimezone(UTC)
    outlook = forecasts(
        (snap(point, cell) for point in positions), start, last_arrival + timedelta(hours=1)
    )

    scored = []
    for route in routes:
        miles = stops[id(route)]
        checkpoints = []
        for mile, covers in zip(miles, miles_covered(miles), strict=True):
            point, seconds = route.at_mile(mile)
            moment = start + timedelta(seconds=seconds)
            weather = outlook[snap(point, cell)].at(moment)
            checkpoints.append(
                Checkpoint(
                    mile=mile,
                    point=point,
                    seconds=seconds,
                    eta=moment.astimezone(timezone_at(point)),
                    covers_miles=covers,
                    weather=weather,
                    assessment=assess(weather, load_lb),
                )
            )
        scored.append(ScoredRoute(route, checkpoints))
    scored.sort(key=lambda option: option.rank)
    return Plan(departure, scored, cell)


def _check_departure(departure: datetime, now: datetime) -> None:
    if departure < now - timedelta(hours=1):
        raise TripError("That departure time has passed at the origin. Choose a later time.")
    if departure > now + LATEST_DEPARTURE:
        raise TripError("Forecasts reach 12 days ahead. Choose an earlier departure.")


def checkpoint_miles(length: float, interval: int) -> list[float]:
    """The start, every `interval` miles, and the destination."""
    miles = [float(mile) for mile in range(0, int(length) + 1, interval) if mile < length]
    # A last checkpoint a mile from the destination would only repeat it.
    if len(miles) > 1 and length - miles[-1] < interval * 0.1:
        miles.pop()
    return [*miles, length]


def miles_covered(miles: list[float]) -> list[float]:
    """Each checkpoint stands for the road halfway to its neighbours."""
    edges = [miles[0]]
    edges += [(a + b) / 2 for a, b in zip(miles, miles[1:], strict=False)]
    edges.append(miles[-1])
    return [b - a for a, b in zip(edges, edges[1:], strict=False)]


def explain(options: list[ScoredRoute], labels: list[str]) -> str:
    """Say why the first route won, using the rule that actually decided it."""
    best, name = options[0], labels[0]
    blocked = best.miles_by_risk[Risk.NO_TRAVEL]
    if blocked:
        return (
            f"Every route crosses No Travel conditions. Route {name} crosses the least, "
            f"{_miles(blocked)}. Wait for a later departure if you can."
        )
    if len(options) == 1:
        return f"Route {name} is the only practical route between these places."

    other, other_name = options[1], labels[1]
    ours, theirs = best.rank, other.rank
    decided = next(
        (i for i, pair in enumerate(zip(ours, theirs, strict=True)) if len({*pair}) > 1), 4
    )
    if decided == 0:
        reason = f"Route {name} has no No Travel miles. Route {other_name} has {_miles(theirs[0])}."
    elif decided in (1, 2):
        level = "Severe" if decided == 1 else "High"
        reason = (
            f"Route {name} has the fewest {level} miles: {ours[decided]}, "
            f"against {theirs[decided]} on Route {other_name}."
        )
    elif decided == 3:
        reason = (
            f"Route {name} has the lowest average risk: {ours[3]:.1f} out of 4, "
            f"against {theirs[3]:.1f} on Route {other_name}."
        )
    else:
        reason = f"Weather risk is equal on Routes {name} and {other_name}, so the faster one wins."

    extra = best.route.duration - min(option.route.duration for option in options)
    if extra >= 60:
        reason += f" It takes {_duration(extra)} longer than the fastest route."
    elif decided != 4:
        reason += " It is also the fastest."
    return reason


def _miles(value: float) -> str:
    whole = max(1, round(value))
    return f"{whole} mile" if whole == 1 else f"{whole} miles"


def _duration(seconds: float) -> str:
    hours, minutes = divmod(round(seconds / 60), 60)
    return " ".join(
        part for part in (f"{hours} h" * bool(hours), f"{minutes} min" * bool(minutes)) if part
    )
