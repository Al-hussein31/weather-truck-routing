from datetime import UTC, datetime, timedelta

import pytest

from trips.errors import TripError
from trips.services import weather
from trips.services.weather import Forecast

START = datetime(2027, 1, 2, 14, tzinfo=UTC)


@pytest.fixture
def forecast():
    return Forecast(START, wind=[10, 20, 40], gust=[15, 30, 50], rain=[0, 0.2, 0.6], snow=[0, 1, 2])


def test_wind_is_interpolated_to_the_minute(forecast):
    assert forecast.at(START + timedelta(minutes=30)).wind_mph == 15
    assert forecast.at(START + timedelta(minutes=90)).gust_mph == 40


def test_rain_and_snow_use_the_hour_being_driven_through(forecast):
    # 14:20 falls in the total reported at 15:00.
    now = forecast.at(START + timedelta(minutes=20))
    assert (now.rain_in_per_hr, now.snow_in_per_hr) == (0.2, 1)
    # Exactly 15:00 is the end of that same hour.
    assert forecast.at(START + timedelta(hours=1)).rain_in_per_hr == 0.2
    assert forecast.at(START + timedelta(minutes=61)).rain_in_per_hr == 0.6


def test_grid_gets_coarser_only_when_over_budget():
    points = [(40 + i * 0.1, -100) for i in range(40)]
    assert weather.cell_size_for(points, budget=50) == weather.FINEST_CELL
    coarse = weather.cell_size_for(points, budget=20)
    assert coarse > weather.FINEST_CELL
    assert len({weather.snap(p, coarse) for p in points}) <= 20


def test_missing_values_are_never_read_as_calm_weather():
    hourly = {name: [1, None] for name in weather.VARIABLES}
    with pytest.raises(TripError):
        weather._parse(hourly, START)


def test_each_place_is_fetched_once(monkeypatch):
    calls = []

    def fake_fetch(points, start, end):
        calls.append(points)
        return [Forecast(start, [0], [0], [0], [0]) for _ in points]

    monkeypatch.setattr(weather, "_fetch", fake_fetch)
    points = [(1.0, 2.0), (3.0, 4.0), (1.0, 2.0)]
    assert len(weather.forecasts(points, START, START)) == 2
    weather.forecasts(points, START, START)
    assert calls == [[(1.0, 2.0), (3.0, 4.0)]]
