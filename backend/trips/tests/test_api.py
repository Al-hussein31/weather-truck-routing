import pytest
from rest_framework.test import APIClient

from trips import views
from trips.errors import RateLimited

GOOD = {
    "origin": {"lat": 41.88, "lng": -87.63},
    "destination": {"lat": 39.74, "lng": -104.99},
    "departure": "2027-01-02T08:00",
    "load_lb": 42000,
    "interval_miles": 25,
}


@pytest.fixture
def api():
    return APIClient(SERVER_NAME="localhost")


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("interval_miles", 30),
        ("load_lb", -1),
        ("departure", "2027-02-31T08:00"),
        ("departure", "tomorrow"),
        ("origin", {"lat": 200, "lng": 0}),
    ],
)
def test_bad_input_is_refused_by_field(api, field, value):
    response = api.post("/api/plan", {**GOOD, field: value}, format="json")
    assert response.status_code == 400
    assert field in response.json()


def test_a_busy_weather_service_is_reported_plainly(api, monkeypatch):
    def busy(**kwargs):
        raise RateLimited("The weather service is busy. Try again in one minute.")

    monkeypatch.setattr(views.planner, "plan_trip", busy)
    response = api.post("/api/plan", GOOD, format="json")
    assert response.status_code == 429
    assert "busy" in response.json()["detail"]


def test_short_place_queries_do_not_reach_the_service(api):
    assert api.get("/api/places?q=a").json() == []
