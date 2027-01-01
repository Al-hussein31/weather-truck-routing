from rest_framework.decorators import api_view
from rest_framework.response import Response

from .serializers import HeatmapRequest, TripRequest, heatmap_response, plan_response
from .services import corridor, places, planner


@api_view(["GET"])
def search_places(request):
    query = request.query_params.get("q", "").strip()
    return Response(places.search(query) if len(query) >= 2 else [])


@api_view(["POST"])
def plan(request):
    form = TripRequest(data=request.data)
    form.is_valid(raise_exception=True)
    trip = form.validated_data
    result = planner.plan_trip(
        origin=trip["origin"],
        destination=trip["destination"],
        departure_local=trip["departure"],
        load_lb=trip["load_lb"],
        interval_miles=trip["interval_miles"],
    )
    return Response(plan_response(result, trip["load_lb"]))


@api_view(["POST"])
def heatmap(request):
    form = HeatmapRequest(data=request.data)
    form.is_valid(raise_exception=True)
    return Response(heatmap_response(*corridor.corridor_forecast(**form.validated_data)))
