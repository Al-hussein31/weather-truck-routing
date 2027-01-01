"""Three distinct route options from public routing APIs.

Valhalla is used first because it has a truck profile (speeds, weight, height).
Its public server has a distance limit, so longer trips, and any trip Valhalla
can't answer, use OSRM. One trip never mixes the two, because their travel times differ.

Both often return fewer than three routes. The gap is filled by routing through
real highway points to either side of the direct line, and keeping only results
that are sensible and clearly different.
"""

import logging
import re
from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from itertools import batched

import httpx

from trips.errors import ServiceUnavailable, TripError

from .geo import Point, decode_polyline, miles_between, offset_point
from .http import fetch_json

logger = logging.getLogger(__name__)

VALHALLA_URL = "https://valhalla1.openstreetmap.de"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving"
# The server allows 930 miles between stops, added up. This leaves room for a detour.
VALHALLA_MAX_MI = 800

OPTIONS_WANTED = 3
SLOWEST_RATIO = 1.5  # an option this much slower than the fastest isn't an option
MAX_OVERLAP = 0.8  # routes sharing more road than this are the same route
EMPTY_TRUCK_LB = 33_000
TONNES_PER_LB = 0.000453592
MILES_PER_METER = 0.000621371

# (how far along the direct line, how far to the side), best guesses first.
DETOURS = [
    (along, side)
    for side in (0.12, 0.22, 0.06)
    for along in (0.5, 0.35, 0.65)
    for side in (side, -side)
]
HIGHWAY = re.compile(r"^(I|US|[A-Z]{2}) ?-?(\d+[A-Z]?)\b")


@dataclass(frozen=True)
class Step:
    points: list[Point]
    miles: float
    seconds: float
    roads: tuple[str, ...]


@dataclass(frozen=True)
class Route:
    """A line on the map where every point knows its mile and its time."""

    name: str
    points: list[Point]
    miles: list[float]
    seconds: list[float]
    truck_profile: bool

    @property
    def length(self) -> float:
        return self.miles[-1]

    @property
    def duration(self) -> float:
        return self.seconds[-1]

    def at_mile(self, mile: float) -> tuple[Point, float]:
        """The position, and the seconds since departure, at a given mile."""
        i = min(max(bisect_left(self.miles, mile), 1), len(self.miles) - 1)
        span = self.miles[i] - self.miles[i - 1]
        share = min(max((mile - self.miles[i - 1]) / span, 0), 1) if span else 0
        a, b = self.points[i - 1], self.points[i]
        seconds = self.seconds[i - 1] + (self.seconds[i] - self.seconds[i - 1]) * share
        return (a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share), seconds


def find_routes(origin: Point, destination: Point, load_lb: float) -> list[Route]:
    """Up to three distinct routes, fastest first."""
    provider, routes = _direct_routes(origin, destination, load_lb)
    chosen = pick_distinct(routes)
    if len(chosen) < OPTIONS_WANTED:
        for pair in batched(_highway_points(origin, destination), 2):
            with ThreadPoolExecutor(max_workers=2) as pool:
                found = pool.map(
                    lambda via: _try_via(provider, origin, via, destination, load_lb), pair
                )
                routes += [route for route in found if route]
            chosen = pick_distinct(routes)
            if len(chosen) == OPTIONS_WANTED:
                break
    return chosen


def _direct_routes(origin, destination, load_lb):
    stops = [origin, destination]
    if miles_between(origin, destination) <= VALHALLA_MAX_MI:
        try:
            return valhalla_routes, valhalla_routes(stops, load_lb)
        except TripError as error:
            # Either an outage, or a road the map data wrongly closes to trucks.
            logger.warning("No answer from the truck router, using OSRM: %s", error)
    return osrm_routes, osrm_routes(stops, load_lb)


def _try_via(provider, origin, via, destination, load_lb) -> Route | None:
    try:
        route = without_loops(provider([origin, via, destination], load_lb)[0])
    except TripError as error:
        logger.info("No option through %s: %s", via, error)
        return None
    return None if doubles_back(route) else route


def without_loops(route: Route, longest: float = 80) -> Route:
    """Cut out any side trip that leaves a point and comes back to it.

    Passing through a chosen highway point can mean driving past it, turning
    round and rejoining the same road. The road itself is the option we want.
    """
    last_visit = {point: i for i, point in enumerate(route.points)}
    points, miles, seconds = [], [], []
    cut_miles = cut_seconds = 0.0
    i = 0
    while i < len(route.points):
        points.append(route.points[i])
        miles.append(route.miles[i] - cut_miles)
        seconds.append(route.seconds[i] - cut_seconds)
        again = last_visit[route.points[i]]
        if again > i and route.miles[again] - route.miles[i] <= longest:
            cut_miles += route.miles[again] - route.miles[i]
            cut_seconds += route.seconds[again] - route.seconds[i]
            i = again
        i += 1
    return replace(route, points=points, miles=miles, seconds=seconds)


def pick_distinct(routes: list[Route]) -> list[Route]:
    chosen: list[Route] = []
    for route in sorted(routes, key=lambda r: r.duration):
        too_slow = chosen and route.duration > chosen[0].duration * SLOWEST_RATIO
        if too_slow or any(overlap(route, other) > MAX_OVERLAP for other in chosen):
            continue
        chosen.append(route)
    return chosen[:OPTIONS_WANTED]


def overlap(route: Route, other: Route) -> float:
    """The share of `route` that runs within a mile or two of `other`."""
    size = 0.02
    step = max(1.0, other.length / 1500)

    def cells(line: Route, every: float):
        for i in range(int(line.length / every) + 1):
            lat, lng = line.at_mile(i * every)[0]
            yield round(lat / size), round(lng / size)

    near = {
        (row + dr, col + dc)
        for row, col in cells(other, step)
        for dr in (-1, 0, 1)
        for dc in (-1, 0, 1)
    }
    mine = list(cells(route, step))
    return sum(cell in near for cell in mine) / len(mine)


def doubles_back(route: Route) -> bool:
    """True when the route drives out to a point and returns the same way."""
    reach = 2.0
    mile = reach * 2
    while mile < route.length - reach * 2:
        before, after = route.at_mile(mile - reach)[0], route.at_mile(mile + reach)[0]
        if miles_between(before, after) < reach * 0.3:
            return True
        mile += 0.5
    return False


def _highway_points(origin: Point, destination: Point) -> list[Point]:
    """Real highway positions either side of the direct line."""
    distance = miles_between(origin, destination)
    guesses = [offset_point(origin, destination, *detour) for detour in DETOURS]
    road_class = "motorway" if distance > 150 else "primary"
    body = {
        "costing": "truck",
        "verbose": False,
        "locations": [
            {"lat": lat, "lon": lng, "search_filter": {"min_road_class": road_class}}
            for lat, lng in guesses
        ],
    }
    try:
        answers = fetch_json("POST", f"{VALHALLA_URL}/locate", service="routing", json=body)
    except (ServiceUnavailable, httpx.HTTPStatusError) as error:
        logger.info("Highway lookup failed, using plain points: %r", error)
        return guesses[:6]
    found = [
        (answer["edges"][0]["correlated_lat"], answer["edges"][0]["correlated_lon"])
        for answer in answers
        if answer.get("edges")
    ]
    distinct: list[Point] = []
    for point in found:
        if all(miles_between(point, other) > distance * 0.03 for other in distinct):
            distinct.append(point)
    return distinct[:8]


def valhalla_routes(stops: list[Point], load_lb: float) -> list[Route]:
    locations = [{"lat": lat, "lon": lng} for lat, lng in stops]
    for via in locations[1:-1]:
        # Both carriageways are within reach, so the router can pick the right one.
        via |= {"type": "through", "radius": 150}
    body = {
        "locations": locations,
        "costing": "truck",
        "costing_options": {
            "truck": {"weight": round((EMPTY_TRUCK_LB + load_lb) * TONNES_PER_LB, 1)}
        },
        "units": "miles",
        "directions_options": {"language": "en-US"},
    }
    if len(stops) == 2:
        body["alternates"] = OPTIONS_WANTED - 1
    try:
        data = fetch_json("POST", f"{VALHALLA_URL}/route", service="routing", json=body)
    except httpx.HTTPStatusError as error:
        raise TripError("No truck route was found between these places.") from error
    trips = [data["trip"], *(alternate["trip"] for alternate in data.get("alternates", []))]
    return [build_route(_valhalla_steps(trip), truck_profile=True) for trip in trips]


def _valhalla_steps(trip: dict) -> list[Step]:
    steps = []
    for leg in trip["legs"]:
        shape = decode_polyline(leg["shape"])
        for move in leg["maneuvers"]:
            points = shape[move["begin_shape_index"] : move["end_shape_index"] + 1]
            roads = tuple(move.get("street_names", ()))
            steps.append(Step(points, move["length"], move["time"], roads))
    return steps


def osrm_routes(stops: list[Point], load_lb: float) -> list[Route]:
    """Car routing, so `load_lb` has no effect here. The result says so."""
    path = ";".join(f"{lng:.6f},{lat:.6f}" for lat, lng in stops)
    params = {"overview": "false", "steps": "true", "geometries": "polyline6"}
    if len(stops) == 2:
        params["alternatives"] = str(OPTIONS_WANTED)
    else:
        params["continue_straight"] = "true"
    try:
        data = fetch_json("GET", f"{OSRM_URL}/{path}", service="routing", params=params)
    except httpx.HTTPStatusError as error:
        raise TripError("No route was found between these places.") from error
    return [build_route(_osrm_steps(route), truck_profile=False) for route in data["routes"]]


def _osrm_steps(route: dict) -> list[Step]:
    return [
        Step(
            points=decode_polyline(step["geometry"]),
            miles=step["distance"] * MILES_PER_METER,
            seconds=step["duration"],
            roads=tuple(
                part.strip() for part in (step.get("ref") or step["name"]).split(";") if part
            ),
        )
        for leg in route["legs"]
        for step in leg["steps"]
    ]


def build_route(steps: list[Step], *, truck_profile: bool) -> Route:
    """Join steps into one line, spreading each step's time over its own length.

    This keeps city miles slow and highway miles fast, which makes the ETA at a
    checkpoint better than one average speed for the whole trip.
    """
    points, miles, seconds = [steps[0].points[0]], [0.0], [0.0]
    for step in steps:
        gaps = [miles_between(a, b) for a, b in zip(step.points, step.points[1:], strict=False)]
        total = sum(gaps)
        if not total:
            seconds[-1] += step.seconds
            continue
        for point, gap in zip(step.points[1:], gaps, strict=True):
            points.append(point)
            miles.append(miles[-1] + step.miles * gap / total)
            seconds.append(seconds[-1] + step.seconds * gap / total)
    if miles[-1] <= 0:
        raise TripError("The origin and destination are the same place.")
    return Route(route_name(steps), points, miles, seconds, truck_profile)


def route_name(steps: list[Step]) -> str:
    """Name a route by its main roads, in driving order: "I-80 and I-76"."""
    miles_by_road: dict[str, float] = {}
    for step in steps:
        highways = [f"{m[1]}-{m[2]}" for road in step.roads if (m := HIGHWAY.match(road))]
        names = [name.replace("US-", "US ") for name in highways] or list(step.roads[:1])
        if names:
            miles_by_road[names[0]] = miles_by_road.get(names[0], 0) + step.miles
    total = sum(step.miles for step in steps)
    main = sorted(miles_by_road, key=miles_by_road.__getitem__, reverse=True)[:3]
    main = [road for road in main if miles_by_road[road] >= total * 0.1] or main[:1]
    ordered = [road for road in miles_by_road if road in main]
    if not ordered:
        return "Local roads"
    return " and ".join([", ".join(ordered[:-1]), ordered[-1]] if ordered[:-1] else ordered)
