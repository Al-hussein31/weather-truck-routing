"""Small geometry helpers. Points are always (lat, lng) in degrees."""

import math

EARTH_RADIUS_MI = 3958.7613
MILES_PER_DEGREE = 69.0

Point = tuple[float, float]


def miles_between(a: Point, b: Point) -> float:
    lat1, lat2 = math.radians(a[0]), math.radians(b[0])
    d_lat = lat2 - lat1
    d_lng = math.radians(b[1] - a[1])
    h = math.sin(d_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(d_lng / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(min(1.0, math.sqrt(h)))


def decode_polyline(encoded: str, precision: int = 6) -> list[Point]:
    """Decode the polyline format used by both Valhalla and OSRM."""
    scale = 10**precision
    points: list[Point] = []
    totals = [0, 0]
    axis = shift = value = 0
    for char in encoded:
        bits = ord(char) - 63
        value |= (bits & 0x1F) << shift
        shift += 5
        if bits < 0x20:
            totals[axis] += ~(value >> 1) if value & 1 else value >> 1
            if axis:
                points.append((totals[0] / scale, totals[1] / scale))
            axis, shift, value = 1 - axis, 0, 0
    return points


def simplify(points: list[Point], tolerance: float = 0.0008) -> list[int]:
    """Douglas-Peucker: the indexes of the points to keep.

    It drops points the eye can't see, so the map stays quick.
    """
    if len(points) < 3:
        return list(range(len(points)))
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        (ay, ax), (by, bx) = points[first], points[last]
        dx, dy = bx - ax, by - ay
        length = math.hypot(dx, dy)
        worst, worst_at = tolerance, None
        for i in range(first + 1, last):
            py, px = points[i]
            if length:
                distance = abs(dy * (px - ax) - dx * (py - ay)) / length
            else:
                distance = math.hypot(px - ax, py - ay)
            if distance > worst:
                worst, worst_at = distance, i
        if worst_at is not None:
            keep.add(worst_at)
            stack += [(first, worst_at), (worst_at, last)]
    return sorted(keep)


def offset_point(a: Point, b: Point, along: float, sideways: float) -> Point:
    """A point `along` of the way from a to b, pushed `sideways` off the line.

    Both are fractions of the straight distance. Positive is to the left.
    """
    shrink = math.cos(math.radians((a[0] + b[0]) / 2))
    dy, dx = b[0] - a[0], (b[1] - a[1]) * shrink
    return (
        a[0] + dy * along + dx * sideways,
        a[1] + (dx * along - dy * sideways) / shrink,
    )
