from huntsite.content.utils import get_has_any_update_entries


def has_any_update_entries(request):
    return {"has_any_update_entries": get_has_any_update_entries()}
