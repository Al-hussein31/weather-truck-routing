"""Hourly forecasts from Open-Meteo (free, no key, 600 points a minute)."""

import math
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta

import httpx
from django.core.cache import cache

from trips.errors import ServiceUnavailable, TripError

from .geo import Point
from .http import fetch_json
from .risk import Weather

URL = "https://api.open-meteo.com/v1/forecast"
VARIABLES = ["wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall"]
BATCH_SIZE = 120
CACHE_SECONDS = 30 * 60
HORIZON = timedelta(days=15)
HOUR = timedelta(hours=1)
# About 7 miles, finer than the forecast models themselves.
FINEST_CELL = 0.1


@dataclass(frozen=True)
class Forecast:
    """Hourly values for one place. Index 0 is `start`, a whole hour in UTC."""

    start: datetime
    wind: list[float]
    gust: list[float]
    rain: list[float]
    snow: list[float]

    def at(self, moment: datetime) -> Weather:
        """Weather at an exact minute.

        Wind is a reading taken on the hour, so it is interpolated. Rain and snow
        are totals for the hour that ends at each timestamp, so 14:20 reads the
        15:00 value.
        """
        hours = (moment - self.start) / HOUR
        last = len(self.wind) - 1
        before = min(max(math.floor(hours), 0), last)
        after = min(before + 1, last)
        share = min(max(hours - before, 0), 1)
        bucket = min(max(math.ceil(hours), 0), last)

        def between(series: list[float]) -> float:
            return series[before] + (series[after] - series[before]) * share

        return Weather(
            wind_mph=between(self.wind),
            gust_mph=between(self.gust),
            rain_in_per_hr=self.rain[bucket],
            snow_in_per_hr=self.snow[bucket],
        )


def floor_hour(moment: datetime) -> datetime:
    return moment.replace(minute=0, second=0, microsecond=0)


def snap(point: Point, cell: float) -> Point:
    return round(round(point[0] / cell) * cell, 3), round(round(point[1] / cell) * cell, 3)


def cell_size_for(points: Iterable[Point], budget: int) -> float:
    """The finest grid that keeps the number of forecasts within the budget."""
    points = list(points)
    cell = FINEST_CELL
    while len({snap(point, cell) for point in points}) > budget:
        cell += 0.05
    return cell


def forecasts(points: Iterable[Point], start: datetime, end: datetime) -> dict[Point, Forecast]:
    """Forecasts for each distinct point, for the whole hours from start to end."""
    start, end = floor_hour(start), floor_hour(end)
    keys = {
        f"wx:{lat}:{lng}:{start:%Y%m%d%H}:{end:%Y%m%d%H}": (lat, lng)
        for lat, lng in dict.fromkeys(points)
    }
    found = cache.get_many(keys)
    missing = [key for key in keys if key not in found]
    batches = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
    if batches:
        with ThreadPoolExecutor(max_workers=4) as pool:
            fetched = pool.map(lambda b: _fetch([keys[k] for k in b], start, end), batches)
            for batch, results in zip(batches, fetched, strict=True):
                fresh = dict(zip(batch, results, strict=True))
                cache.set_many(fresh, CACHE_SECONDS)
                found |= fresh
    return {keys[key]: forecast for key, forecast in found.items()}


def _fetch(points: list[Point], start: datetime, end: datetime) -> list[Forecast]:
    count = len(points)
    body = {
        "latitude": [lat for lat, _ in points],
        "longitude": [lng for _, lng in points],
        "hourly": VARIABLES,
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "start_hour": [f"{start:%Y-%m-%dT%H:00}"] * count,
        "end_hour": [f"{end:%Y-%m-%dT%H:00}"] * count,
    }
    try:
        data = fetch_json("POST", URL, service="weather", json=body)
    except httpx.HTTPStatusError as error:
        raise ServiceUnavailable("The weather service refused the request.") from error
    places = data if isinstance(data, list) else [data]
    if len(places) != count:
        raise ServiceUnavailable("The weather service returned an incomplete forecast.")
    return [_parse(place["hourly"], start) for place in places]


def _parse(hourly: dict, start: datetime) -> Forecast:
    if any(value is None for name in VARIABLES for value in hourly[name]):
        # Never treat a missing forecast as calm weather.
        raise TripError("There is no complete forecast for this trip yet. Choose an earlier date.")
    return Forecast(
        start=start,
        wind=hourly["wind_speed_10m"],
        gust=hourly["wind_gusts_10m"],
        rain=[
            round(steady + shower, 3)
            for steady, shower in zip(hourly["rain"], hourly["showers"], strict=True)
        ],
        snow=hourly["snowfall"],
    )
