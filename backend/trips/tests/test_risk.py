import pytest

from trips.services.risk import Risk, Weather, assess

LIGHT, HEAVY, VERY_HEAVY = 30_000, 30_001, 40_001


def level(load=LIGHT, wind=0.0, rain=0.0, snow=0.0):
    return assess(Weather(wind, wind, rain, snow), load).risk


@pytest.mark.parametrize(
    ("wind", "expected"),
    [
        (0, Risk.LOW),
        (24.9, Risk.LOW),
        (25, Risk.MODERATE),
        (34.9, Risk.MODERATE),
        (35, Risk.HIGH),
        (44.9, Risk.HIGH),
        (45, Risk.SEVERE),
        (54.9, Risk.SEVERE),
        (55, Risk.NO_TRAVEL),
    ],
)
def test_wind_table(wind, expected):
    assert level(wind=wind) == expected


@pytest.mark.parametrize(
    ("rain", "expected"),
    [
        (0.09, Risk.LOW),
        (0.10, Risk.MODERATE),
        (0.25, Risk.HIGH),
        (0.50, Risk.SEVERE),
        (1.00, Risk.SEVERE),
        (1.01, Risk.NO_TRAVEL),
    ],
)
def test_rain_table(rain, expected):
    assert level(rain=rain) == expected


@pytest.mark.parametrize(
    ("snow", "expected"),
    [
        (0.49, Risk.LOW),
        (0.5, Risk.MODERATE),
        (1.0, Risk.HIGH),
        (2.0, Risk.SEVERE),
        (3.0, Risk.SEVERE),
        (3.1, Risk.NO_TRAVEL),
    ],
)
def test_snow_table(snow, expected):
    assert level(snow=snow) == expected


@pytest.mark.parametrize(
    ("load", "wind", "expected"),
    [
        # 55 mph or more stops every load
        (0, 55, Risk.NO_TRAVEL),
        # 45 to 54 mph with more than 30,000 lb
        (30_000, 50, Risk.SEVERE),
        (HEAVY, 45, Risk.NO_TRAVEL),
        (HEAVY, 54, Risk.NO_TRAVEL),
        (HEAVY, 44.9, Risk.HIGH),
        # 35 to 44 mph with more than 40,000 lb
        (40_000, 40, Risk.HIGH),
        (VERY_HEAVY, 35, Risk.SEVERE),
        (VERY_HEAVY, 44.9, Risk.SEVERE),
        (VERY_HEAVY, 45, Risk.NO_TRAVEL),
        (VERY_HEAVY, 34.9, Risk.MODERATE),
    ],
)
def test_load_rules(load, wind, expected):
    assert level(load=load, wind=wind) == expected


def test_load_does_not_change_rain_or_snow():
    assert level(VERY_HEAVY, rain=0.3) == level(LIGHT, rain=0.3) == Risk.HIGH
    assert level(VERY_HEAVY, snow=1.5) == level(LIGHT, snow=1.5) == Risk.HIGH


def test_the_worst_condition_decides_and_is_named():
    result = assess(Weather(wind_mph=30, gust_mph=40, rain_in_per_hr=0.6, snow_in_per_hr=0), LIGHT)
    assert (result.risk, result.cause) == (Risk.SEVERE, "rain")
    assert assess(Weather(5, 9, 0, 0), LIGHT).cause is None
