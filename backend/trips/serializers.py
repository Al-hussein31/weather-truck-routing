"""What the API accepts, and the shape of what it returns."""

from datetime import datetime

from rest_framework import serializers

from .services import corridor, planner, risk
from .services.geo import simplify

MAX_LINE_POINTS = 8000


class PointField(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lng = serializers.FloatField(min_value=-180, max_value=180)

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        return value["lat"], value["lng"]


class TripRequest(serializers.Serializer):
    origin = PointField()
    destination = PointField()
    departure = serializers.RegexField(
        r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$",
        error_messages={"invalid": "Use the local time at the origin, as 2027-01-31T08:00."},
    )
    load_lb = serializers.FloatField(min_value=0, max_value=80_000)
    interval_miles = serializers.ChoiceField(choices=[10, 25, 50])

    def validate_departure(self, value):
        try:
            return datetime.fromisoformat(value)
        except ValueError as error:
            raise serializers.ValidationError("That date doesn't exist.") from error


class HeatmapRequest(serializers.Serializer):
    departure = serializers.DateTimeField()
    lines = serializers.ListField(
        child=serializers.ListField(
            child=serializers.ListField(
                child=serializers.FloatField(min_value=-180, max_value=180),
                min_length=2,
                max_length=2,
            ),
            min_length=2,
            max_length=MAX_LINE_POINTS,
        ),
        min_length=1,
        max_length=3,
    )

    def validate_lines(self, lines):
        """GeoJSON order (lng, lat) in, (lat, lng) out."""
        return [[(lat, lng) for lng, lat in line] for line in lines]


def plan_response(plan: planner.Plan, load_lb: float) -> dict:
    labels = ["A", "B", "C"][: len(plan.routes)]
    return {
        "departure": plan.departure.isoformat(),
        "timezone": str(plan.departure.tzinfo),
        "bounds": risk.bounds_for(load_lb),
        "recommendation": {
            "route_id": labels[0],
            "safe": plan.safe,
            "reason": planner.explain(plan.routes, labels),
        },
        "routes": [
            _route(label, option) for label, option in zip(labels, plan.routes, strict=True)
        ],
        "truck_routing": all(option.route.truck_profile for option in plan.routes),
    }


def _route(label: str, option: planner.ScoredRoute) -> dict:
    route = option.route
    shape = simplify(route.points)
    seconds = dict(zip(route.points, route.seconds, strict=True))
    miles = option.miles_by_risk
    return {
        "id": label,
        "name": route.name,
        "miles": round(route.length, 1),
        "seconds": round(route.duration),
        "line": [[round(lng, 5), round(lat, 5)] for lat, lng in shape],
        "line_seconds": [round(seconds[point]) for point in shape],
        "miles_by_risk": [round(miles[level], 1) for level in risk.Risk],
        "average_risk": round(option.average_risk, 2),
        "worst_risk": option.worst_risk,
        "checkpoints": [_checkpoint(checkpoint) for checkpoint in option.checkpoints],
    }


def _checkpoint(checkpoint: planner.Checkpoint) -> dict:
    weather = checkpoint.weather
    return {
        "mile": round(checkpoint.mile, 1),
        "lat": round(checkpoint.point[0], 5),
        "lng": round(checkpoint.point[1], 5),
        "seconds": round(checkpoint.seconds),
        "eta": checkpoint.eta.isoformat(timespec="minutes"),
        "timezone": str(checkpoint.eta.tzinfo),
        "covers_miles": round(checkpoint.covers_miles, 1),
        "wind": round(weather.wind_mph, 1),
        "gust": round(weather.gust_mph, 1),
        "rain": round(weather.rain_in_per_hr, 2),
        "snow": round(weather.snow_in_per_hr, 2),
        "risk": checkpoint.assessment.risk,
        "cause": checkpoint.assessment.cause,
    }


def heatmap_response(grid: corridor.Grid, start, outlook) -> dict:
    return {
        "start": start.isoformat(),
        "frames": corridor.FRAMES,
        "west": grid.west,
        "north": grid.north,
        "step": grid.step,
        "columns": grid.columns,
        "rows": grid.rows,
        "cells": [row * grid.columns + column for row, column in grid.cells],
        "wind": [[round(value, 1) for value in forecast.wind] for forecast in outlook],
        "rain": [[round(value, 2) for value in forecast.rain] for forecast in outlook],
        "snow": [[round(value, 2) for value in forecast.snow] for forecast in outlook],
    }
