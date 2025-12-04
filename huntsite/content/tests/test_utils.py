from django.core.cache import caches
import pytest

from huntsite.content.factories import UpdateEntryFactory
from huntsite.content.models import UpdateEntry
from huntsite.content.utils import HAS_ANY_UPDATE_ENTRIES_KEY, get_has_any_update_entries

pytestmark = pytest.mark.django_db


@pytest.mark.django_db(transaction=True)
def test_has_any_update_entries_cache():
    cache = caches["default"]

    # Initially, cache should be empty
    assert cache.get(HAS_ANY_UPDATE_ENTRIES_KEY) is None

    # Initially, there are no update entries
    assert not UpdateEntry.objects.exists()
    assert get_has_any_update_entries() is False
    assert cache.get(HAS_ANY_UPDATE_ENTRIES_KEY) is False

    # Create an update entry
    entry1 = UpdateEntryFactory()
    # The cache should now reflect that there is at least one update entry
    assert get_has_any_update_entries() is True
    assert cache.get(HAS_ANY_UPDATE_ENTRIES_KEY) is True

    # Create another update entry
    entry2 = UpdateEntryFactory()
    # The cache should still reflect that there is at least one update entry
    assert get_has_any_update_entries() is True

    # Delete entry1
    entry1.delete()
    # The cache should still reflect that there is at least one update entry
    assert get_has_any_update_entries() is True

    # Delete entry2
    entry2.delete()
    # The cache should now reflect that there are no update entries
    assert get_has_any_update_entries() is False
    assert cache.get(HAS_ANY_UPDATE_ENTRIES_KEY) is False
