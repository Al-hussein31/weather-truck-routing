"""Turns a trip request into scored routes and one recommendation."""

from collections.abc import Callable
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


@dataclass(frozen=True)
class Preference:
    """One rule for choosing a route: less is better, and close enough is equal."""

    label: str
    value: Callable[[ScoredRoute], float]
    close_enough: float


# The brief's order. No Travel comes first because those roads are not an option.
# Without "close enough", 0.02 less average risk would be worth hours of driving.
PREFERENCES = [
    Preference("No Travel miles", lambda o: o.miles_by_risk[Risk.NO_TRAVEL], 1),
    Preference("Severe miles", lambda o: o.miles_by_risk[Risk.SEVERE], 1),
    Preference("High miles", lambda o: o.miles_by_risk[Risk.HIGH], 1),
    Preference("average risk", lambda o: o.average_risk, 0.1),
]


def rank(options: list[ScoredRoute]) -> list[ScoredRoute]:
    """Best first. Each rule only judges the routes that passed the one before."""
    remaining, ranked = list(options), []
    while remaining:
        passed = remaining
        for preference in PREFERENCES:
            passed = [o for o in passed if not _loses(preference, o, passed)]
        best = min(passed, key=lambda option: option.route.duration)
        ranked.append(best)
        remaining = [option for option in remaining if option is not best]
    return ranked


def _loses(preference: Preference, option: ScoredRoute, rivals: list[ScoredRoute]) -> bool:
    least = min(preference.value(rival) for rival in rivals)
    return preference.value(option) > least + preference.close_enough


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
    return Plan(departure, rank(scored), cell)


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
    """Say why the first route won, in terms of the rule that decided it."""
    names = dict(zip(map(id, options), labels, strict=True))
    best, name = options[0], labels[0]
    blocked = best.miles_by_risk[Risk.NO_TRAVEL]
    if blocked:
        return (
            f"Every route crosses No Travel conditions. Route {name} is the least exposed, "
            f"with {_miles(blocked)}. Wait for a later departure if you can."
        )
    if len(options) == 1:
        return f"Route {name} is the only practical route between these places."

    fastest = min(options, key=lambda option: option.route.duration)
    # A driver wants to know why not the fastest, or else why not the runner-up.
    other = options[1] if best is fastest else fastest
    decisive = next((p for p in PREFERENCES if _loses(p, other, [best, other])), None)
    extra = best.route.duration - fastest.route.duration
    if decisive is None:
        reason = f"Weather risk is about equal on Routes {name} and {names[id(other)]}"
        if best is fastest:
            return f"{reason}, so the faster one wins."
        return f"{reason}. Route {name} has the better overall balance."

    ours, theirs = decisive.value(best), decisive.value(other)
    digits = 2 if decisive.label == "average risk" else 0
    reason = (
        f"Route {name} has lower average risk"
        if decisive.label == "average risk"
        else f"Route {name} has fewer {decisive.label}"
    )
    reason += f" than Route {names[id(other)]}: {ours:.{digits}f} against {theirs:.{digits}f}."
    if best is fastest:
        return f"{reason} It is also the fastest."
    return f"{reason} It takes {_duration(extra)} longer than the fastest route."


def _miles(value: float) -> str:
    whole = max(1, round(value))
    return f"{whole} mile" if whole == 1 else f"{whole} miles"


def _duration(seconds: float) -> str:
    hours, minutes = divmod(round(seconds / 60), 60)
    return " ".join(
        part for part in (f"{hours} h" * bool(hours), f"{minutes} min" * bool(minutes)) if part
    )
