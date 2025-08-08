import enum

from django.apps import apps
from django.conf import settings
from django.utils import timezone

from huntsite.core.enums import HuntState
from huntsite.core.sessions import get_time_travel_at
from huntsite.users.utils import is_tester


def get_hunt_state(now):
    """Determine curent hunt state."""
    if now >= settings.HUNT_IS_ENDED_DATETIME:
        return HuntState.ENDED
    elif now >= settings.HUNT_IS_LIVE_DATETIME:
        return HuntState.LIVE
    else:
        return HuntState.PREHUNT


def is_wrapup_available(request):
    """Determine if wrapup is available."""
    if (
        request.user.is_authenticated
        and is_tester(request.user)
        and (time_traveling_at := get_time_travel_at(request))
    ):
        now = time_traveling_at
    else:
        now = timezone.now()
    wrapup_entry = apps.get_model("content", "WrapupEntry").get_solo()
    return wrapup_entry.is_available_at(now)
