"""Place search for the origin and destination boxes (Photon, OpenStreetMap)."""

from django.core.cache import cache

from .http import fetch_json
from .planner import timezone_at

URL = "https://photon.komoot.io/api/"
COUNTRIES = {"US", "CA", "MX"}
NORTH_AMERICA = "-168,14,-52,72"
CACHE_SECONDS = 24 * 60 * 60


def search(query: str) -> list[dict]:
    query = " ".join(query.lower().split())
    key = "place:" + query.encode().hex()[:200]
    places = cache.get(key)
    if places is None:
        params = {"q": query, "limit": 12, "lang": "en", "bbox": NORTH_AMERICA}
        data = fetch_json("GET", URL, service="place search", params=params)
        places = _distinct(data["features"])[:5]
        cache.set(key, places, CACHE_SECONDS)
    return places


def _distinct(features: list[dict]) -> list[dict]:
    places: dict[str, dict] = {}
    for feature in features:
        info = feature["properties"]
        if info.get("countrycode") not in COUNTRIES or info.get("type") in ("county", "state"):
            continue
        lng, lat = feature["geometry"]["coordinates"]
        label = _label(info)
        places.setdefault(
            label,
            {"label": label, "lat": lat, "lng": lng, "timezone": timezone_at((lat, lng)).key},
        )
    return list(places.values())


def _label(info: dict) -> str:
    street = " ".join(filter(None, [info.get("housenumber"), info.get("street")]))
    name = info.get("name") or street
    parts = [name, street if street != name else None, info.get("city"), info.get("state")]
    if info["countrycode"] != "US":
        parts.append(info.get("country"))
    return ", ".join(dict.fromkeys(part for part in parts if part))
