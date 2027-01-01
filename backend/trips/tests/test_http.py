import httpx
import pytest

from trips.errors import RateLimited, ServiceUnavailable
from trips.services import http


def answer_with(monkeypatch, reason):
    answer = httpx.Response(429, json={"reason": reason})
    monkeypatch.setattr(httpx.Client, "request", lambda *args, **kwargs: answer)


def test_a_minute_limit_asks_the_browser_to_wait(monkeypatch):
    answer_with(monkeypatch, "Minutely API request limit exceeded.")
    with pytest.raises(RateLimited, match="one minute"):
        http.fetch_json("GET", "https://example.test", service="weather")


@pytest.mark.parametrize(("period", "wait"), [("Hourly", "in an hour"), ("Daily", "tomorrow")])
def test_a_longer_limit_is_not_retried(monkeypatch, period, wait):
    answer_with(monkeypatch, f"{period} API request limit exceeded.")
    with pytest.raises(ServiceUnavailable, match=wait) as caught:
        http.fetch_json("GET", "https://example.test", service="weather")
    assert not isinstance(caught.value, RateLimited)
