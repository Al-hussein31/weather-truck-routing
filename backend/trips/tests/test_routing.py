import pytest

from trips.errors import ServiceUnavailable, TripError
from trips.services import routing
from trips.services.geo import decode_polyline, miles_between, simplify
from trips.services.routing import Route, Step, build_route, doubles_back, pick_distinct


def line(points, seconds=3600.0, name="road"):
    return build_route([Step(points, 60, seconds, (name,))], truck_profile=True)


def parallel(offset, seconds):
    return line([(40 + offset, -100 + i * 0.1) for i in range(12)], seconds)


def test_decode_polyline_matches_the_published_example():
    points = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", precision=5)
    assert points == [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]


def test_a_degree_of_latitude_is_about_69_miles():
    assert miles_between((40, -100), (41, -100)) == pytest.approx(69.1, abs=0.1)


def test_simplify_keeps_corners_and_drops_straight_points():
    points = [(0, 0), (0, 1), (0, 2), (1, 2), (2, 2)]
    assert [points[i] for i in simplify(points)] == [(0, 0), (0, 2), (2, 2)]


def test_time_follows_each_step_not_one_average_speed():
    city = Step([(40, -100), (40, -99.9)], miles=5, seconds=900, roads=("Main St",))
    highway = Step([(40, -99.9), (40, -99)], miles=45, seconds=2700, roads=("I 80",))
    route = build_route([city, highway], truck_profile=True)
    assert route.length == 50
    assert route.at_mile(5)[1] == pytest.approx(900)
    assert route.at_mile(27.5)[1] == pytest.approx(900 + 1350)
    assert route.name == "Main St and I-80"


def test_routes_are_named_by_main_highways_in_driving_order():
    points = [(40, -100), (40, -99)]
    steps = [
        Step(points, 2, 1, ("Elm Street",)),
        Step(points, 80, 1, ("I 80 West", "US 6")),
        Step(points, 50, 1, ("US 24",)),
    ]
    assert build_route(steps, truck_profile=True).name == "I-80 and US 24"


def test_only_different_and_reasonable_routes_are_offered():
    fastest = parallel(0, 3600)
    same_road = parallel(0.001, 3700)
    north, south = parallel(0.5, 4000), parallel(-0.5, 4200)
    far_too_slow = parallel(1.5, 3600 * 1.6)
    chosen = pick_distinct([far_too_slow, south, same_road, north, fastest])
    assert chosen == [fastest, north, south]


def test_a_side_trip_is_cut_out_with_its_miles_and_time():
    out = [(40, -100 + i * 0.1) for i in range(6)]
    spur = [(40.1, -99.5), (40.2, -99.5), (40.1, -99.5), (40, -99.5)]
    onward = [(40, -99.5 + i * 0.1) for i in range(1, 6)]
    route = routing.without_loops(line(out + spur + onward))
    assert route.points == out + onward
    assert route.length < 60 and route.duration < 3600
    assert not doubles_back(route)


def test_driving_out_and_back_is_detected():
    out = [(40, -100 + i * 0.02) for i in range(20)]
    back = [(40.001, lng) for _, lng in reversed(out)]
    assert doubles_back(line(out + back))


@pytest.mark.parametrize("error", [ServiceUnavailable("down"), TripError("no truck route")])
def test_osrm_takes_over_when_the_truck_router_has_no_answer(monkeypatch, error):
    def down(*args):
        raise error

    car = [parallel(0, 3600), parallel(0.5, 3700), parallel(-0.5, 3800)]
    monkeypatch.setattr(routing, "valhalla_routes", down)
    monkeypatch.setattr(routing, "osrm_routes", lambda *args: car)
    assert routing.find_routes((40, -100), (40, -99), 10_000) == car


def test_missing_options_are_filled_through_highway_points(monkeypatch):
    by_via = {(41, -99.5): parallel(0.5, 3700), (39, -99.5): parallel(-0.5, 3800)}

    def provider(stops, load):
        return [by_via[stops[1]]] if len(stops) == 3 else [parallel(0, 3600)]

    monkeypatch.setattr(routing, "valhalla_routes", provider)
    monkeypatch.setattr(routing, "_highway_points", lambda *args: list(by_via))
    found: list[Route] = routing.find_routes((40, -100), (40, -99), 10_000)
    assert [route.duration for route in found] == pytest.approx([3600, 3700, 3800])
