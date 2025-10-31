# conftest.py
import uuid

from django.conf import settings as dj_settings
from django.core.cache import caches
import pytest


@pytest.fixture(scope="session")
def session_uuid() -> str:
    return uuid.uuid4().hex


@pytest.fixture(autouse=True)
def isolate_caches(settings, session_uuid):
    """
    Use a test-session-namespaced cache for LocMemCache caches, and clear them before each test.
    """
    loc_mem_cache_aliases = []
    for alias, cache_config in settings.CACHES.items():
        if cache_config.get("BACKEND") == "django.core.cache.backends.locmem.LocMemCache":
            # Isolate the cache
            cache_config["LOCATION"] = f"{cache_config.get('LOCATION', 'default')}_{session_uuid}"
            loc_mem_cache_aliases.append(alias)

    # Clear after applying namespaces so each test starts empty
    for alias in loc_mem_cache_aliases:
        caches[alias].clear()

    yield

    # Clear again after the test to avoid cross-test contamination
    for alias in loc_mem_cache_aliases:
        caches[alias].clear()
