from django.conf import settings

from huntsite.content.utils import get_has_any_update_entries


def navigation_flags(request):
    return {
        "navbar_updates_enabled": get_has_any_update_entries(),
        "attributions_page_enabled": settings.ATTRIBUTIONS_PAGE_ENABLED,
    }
