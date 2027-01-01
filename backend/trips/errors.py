"""Errors the driver can act on, and how they become API responses."""

from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


class TripError(Exception):
    """Something the driver can fix or wait out. The message is shown as is."""

    status = 422


class ServiceUnavailable(TripError):
    """A routing, weather or place service did not answer."""

    status = 503


class RateLimited(ServiceUnavailable):
    """The free weather service allows a fixed number of points per minute."""

    status = 429


def exception_handler(exc, context):
    if isinstance(exc, TripError):
        return Response({"detail": str(exc)}, status=exc.status)
    return drf_exception_handler(exc, context)
