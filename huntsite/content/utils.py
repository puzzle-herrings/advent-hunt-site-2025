from django.core.cache import caches
from django.db import transaction

from huntsite.content.models import UpdateEntry

HAS_ANY_UPDATE_ENTRIES_KEY = "content:update_entries:has_any"


def get_has_any_update_entries():
    """Return whether there are any update entries, using a cache."""
    cache = caches["default"]
    val = cache.get(HAS_ANY_UPDATE_ENTRIES_KEY)
    if val is None:
        val = UpdateEntry.objects.exists()
        cache.set(HAS_ANY_UPDATE_ENTRIES_KEY, val, timeout=None)
    return val


def invalidate_has_any_update_entries():
    """Invalidate the cached value for whether there are any update entries."""
    cache = caches["default"]
    # Ensure we only clear after the DB commit succeeds
    transaction.on_commit(lambda: cache.delete(HAS_ANY_UPDATE_ENTRIES_KEY))
