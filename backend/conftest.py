import httpx
import pytest


@pytest.fixture(autouse=True)
def isolated(settings, monkeypatch):
    """Tests never touch the network or the shared cache."""
    settings.CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

    def refuse(*args, **kwargs):
        raise AssertionError("A test tried to use the network")

    monkeypatch.setattr(httpx.Client, "request", refuse)
