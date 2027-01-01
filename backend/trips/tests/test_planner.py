from datetime import UTC, datetime, timedelta

import pytest

from trips.errors import TripError
from trips.services import planner
from trips.services.planner import (
    Checkpoint,
    ScoredRoute,
    checkpoint_miles,
    explain,
    miles_covered,
    rank,
)
from trips.services.risk import Assessment, Risk, Weather
from trips.services.routing import Step, build_route
from trips.services.weather import Forecast

CHICAGO, DENVER = (41.88, -87.63), (39.74, -104.99)
NOW = datetime(2027, 1, 2, 12, tzinfo=UTC)
CALM = Weather(0, 0, 0, 0)


def option(hours=10.0, **miles):
    """A scored route with the given miles at each level, e.g. severe=20."""
    parts = {Risk[name.upper()]: value for name, value in miles.items()}
    step = Step([(40, -100), (40, -99)], sum(parts.values()), hours * 3600, ("I 80",))
    checkpoints = [
        Checkpoint(0, (40, -100), 0, NOW, covers, CALM, Assessment(risk, None))
        for risk, covers in parts.items()
    ]
    return ScoredRoute(build_route([step], truck_profile=True), checkpoints)


def best(*options):
    return rank(list(options))[0]


def test_checkpoints_include_start_every_interval_and_destination():
    assert checkpoint_miles(103, 25) == [0, 25, 50, 75, 100, 103]
    assert checkpoint_miles(101, 25) == [0, 25, 50, 75, 101]
    assert checkpoint_miles(100, 25) == [0, 25, 50, 75, 100]
    assert checkpoint_miles(6, 10) == [0, 6]


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_covered_miles_always_add_up_to_the_route(interval):
    assert sum(miles_covered(checkpoint_miles(487.3, interval))) == pytest.approx(487.3)


def test_preference_order_from_the_brief():
    # 1. Fewest Severe miles, even against more High miles and a longer drive
    less_severe = option(hours=14, low=300, high=90, severe=10)
    assert best(option(hours=10, low=380, severe=20), less_severe) is less_severe
    # 2. Fewest High miles
    less_high = option(hours=14, low=200, moderate=180, high=20)
    assert best(option(hours=10, low=350, high=50), less_high) is less_high
    # 3. Lowest average risk
    calmer = option(hours=14, low=350, moderate=50)
    assert best(option(hours=10, low=100, moderate=300), calmer) is calmer
    # 4. Shortest time
    faster = option(hours=9, low=400)
    assert best(option(hours=10, low=400), faster) is faster


def test_no_travel_miles_rule_a_route_out_first():
    blocked = option(hours=8, low=390, no_travel=10)
    passable = option(hours=16, low=300, severe=100)
    assert best(blocked, passable) is passable


def test_a_tiny_risk_difference_does_not_cost_hours():
    quick = option(hours=13, low=762, moderate=75)  # average risk 0.09
    slow = option(hours=15, low=975, moderate=25)  # average risk 0.02
    assert best(slow, quick) is quick


def test_every_route_is_ranked():
    a = option(hours=12, low=400)
    b = option(hours=10, low=380, high=20)
    c = option(hours=9, low=350, severe=50)
    assert rank([c, b, a]) == [a, b, c]


def test_reason_compares_with_the_fastest_route():
    a = option(hours=11, low=400)
    b = option(hours=12, low=380, high=20)
    c = option(hours=10, low=350, severe=50)
    assert explain([a, b, c], ["A", "B", "C"]) == (
        "Route A has fewer Severe miles than Route C: 0 against 50. "
        "It takes 1 h longer than the fastest route."
    )


def test_reason_when_risk_is_equal_or_no_route_is_safe():
    tie = explain([option(hours=9, low=400), option(hours=10, low=400)], ["A", "B"])
    assert "the faster one wins" in tie
    stuck = option(low=100, no_travel=30)
    assert "Every route crosses No Travel" in explain([stuck, stuck], ["A", "B"])


@pytest.fixture
def one_route(monkeypatch):
    """A 10-hour route whose wind rises by 10 mph for every hour after 14:00 UTC."""
    step = Step([CHICAGO, DENVER], 500, 36_000, ("I 80",))
    route = build_route([step], truck_profile=True)
    monkeypatch.setattr(planner, "find_routes", lambda *args: [route])

    def rising(points, start, end):
        hours = int((end - start).total_seconds() // 3600) + 2
        wind = [10.0 * hour for hour in range(hours)]
        calm = [0.0] * hours
        return {point: Forecast(start, wind, wind, calm, calm) for point in points}

    monkeypatch.setattr(planner, "forecasts", rising)


def test_weather_is_read_at_the_trucks_arrival_time(one_route):
    plan = planner.plan_trip(CHICAGO, DENVER, datetime(2027, 1, 2, 8), 20_000, 50, now=NOW)
    checkpoints = plan.routes[0].checkpoints
    # 50 mph, so each 50 miles is one more hour and 10 mph more wind.
    assert [round(c.weather.wind_mph) for c in checkpoints[:5]] == [0, 10, 20, 30, 40]
    assert checkpoints[4].assessment.risk == Risk.HIGH


def test_times_are_local_to_the_origin_and_to_each_checkpoint(one_route):
    plan = planner.plan_trip(CHICAGO, DENVER, datetime(2027, 1, 2, 8), 20_000, 50, now=NOW)
    first, last = plan.routes[0].checkpoints[0], plan.routes[0].checkpoints[-1]
    assert first.eta.isoformat() == "2027-01-02T08:00:00-06:00"
    assert last.eta.isoformat() == "2027-01-02T17:00:00-07:00"


@pytest.mark.parametrize("shift", [timedelta(days=-1), timedelta(days=13)])
def test_departures_outside_the_forecast_are_refused(one_route, shift):
    with pytest.raises(TripError):
        planner.plan_trip(CHICAGO, DENVER, datetime(2027, 1, 2, 8) + shift, 0, 50, now=NOW)
