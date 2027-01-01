"""One shared HTTP client, with retries for dropped connections."""

import logging
from functools import lru_cache

import httpx

from trips.errors import RateLimited, ServiceUnavailable

logger = logging.getLogger(__name__)
ATTEMPTS = 3


@lru_cache(maxsize=1)
def client() -> httpx.Client:
    return httpx.Client(
        timeout=httpx.Timeout(25, connect=6),
        headers={"User-Agent": "weather-truck-routing/1.0"},
    )


def _limit_error(service: str, answer: str) -> ServiceUnavailable:
    """Only a per-minute limit is worth waiting for, so only that one is retried."""
    for period, wait in (("hourly", "in an hour"), ("daily", "tomorrow")):
        if period in answer.lower():
            return ServiceUnavailable(
                f"The free {service} service has reached its {period} limit. Try again {wait}."
            )
    return RateLimited(f"The {service} service is busy. Try again in one minute.")


def fetch_json(method: str, url: str, *, service: str, **kwargs):
    """Return the decoded body. 4xx answers raise httpx.HTTPStatusError."""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            response = client().request(method, url, **kwargs)
            if response.status_code == 429:
                raise _limit_error(service, response.text)
            if response.status_code < 500:
                response.raise_for_status()
                return response.json()
            problem = f"HTTP {response.status_code}"
        except httpx.TransportError as error:
            problem = repr(error)
        logger.warning("%s attempt %d failed: %s", service, attempt, problem)
    raise ServiceUnavailable(f"The {service} service isn't answering. Try again in a moment.")
