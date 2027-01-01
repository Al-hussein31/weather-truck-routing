"""The risk rules from the brief, as data plus one small function.

Every condition has four bounds that split it into five levels. The load rules
only ever move a wind speed up to a higher level, so they are written as a
different set of wind bounds for heavier loads. The same bounds are sent to the
browser, so the heatmap and the checkpoints can never use different rules.
"""

from dataclasses import dataclass
from enum import IntEnum


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


HEAVY_LB = 30_000
VERY_HEAVY_LB = 40_000

# Lower bound of Moderate, High, Severe and No Travel.
WIND_MPH = (25, 35, 45, 55)
RAIN_IN_PER_HR = (0.10, 0.25, 0.50, 1.00)
SNOW_IN_PER_HR = (0.5, 1.0, 2.0, 3.0)


@dataclass(frozen=True)
class Weather:
    wind_mph: float
    gust_mph: float
    rain_in_per_hr: float
    snow_in_per_hr: float


@dataclass(frozen=True)
class Assessment:
    risk: Risk
    cause: str | None  # "wind", "rain" or "snow"; None when everything is Low


def wind_bounds(load_lb: float) -> tuple[float, float, float, float]:
    moderate, high, severe, no_travel = WIND_MPH
    if load_lb > HEAVY_LB:
        no_travel = severe  # 45 to 54 mph becomes No Travel
    if load_lb > VERY_HEAVY_LB:
        severe = high  # 35 to 44 mph becomes Severe
    return moderate, high, severe, no_travel


def _level(value: float, bounds: tuple[float, ...], *, top_inclusive: bool) -> Risk:
    """A value on a shared bound takes the higher level.

    The brief writes the top rain and snow level as "more than" and the top wind
    level as "55 or more", which is what `top_inclusive` controls.
    """
    moderate, high, severe, no_travel = bounds
    if value > no_travel or (top_inclusive and value == no_travel):
        return Risk.NO_TRAVEL
    if value >= severe:
        return Risk.SEVERE
    if value >= high:
        return Risk.HIGH
    if value >= moderate:
        return Risk.MODERATE
    return Risk.LOW


def assess(weather: Weather, load_lb: float) -> Assessment:
    """The worst of wind, rain and snow decides the level."""
    levels = {
        "wind": _level(weather.wind_mph, wind_bounds(load_lb), top_inclusive=True),
        "rain": _level(weather.rain_in_per_hr, RAIN_IN_PER_HR, top_inclusive=False),
        "snow": _level(weather.snow_in_per_hr, SNOW_IN_PER_HR, top_inclusive=False),
    }
    cause = max(levels, key=levels.__getitem__)
    risk = levels[cause]
    return Assessment(risk=risk, cause=cause if risk > Risk.LOW else None)


def bounds_for(load_lb: float) -> dict[str, list[float]]:
    return {
        "wind": list(wind_bounds(load_lb)),
        "rain": list(RAIN_IN_PER_HR),
        "snow": list(SNOW_IN_PER_HR),
    }
