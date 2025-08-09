from django.conf import settings

from huntsite.core.enums import HuntState


def get_hunt_state(now):
    """Determine curent hunt state."""
    if now >= settings.HUNT_IS_ENDED_DATETIME:
        return HuntState.ENDED
    elif now >= settings.HUNT_IS_LIVE_DATETIME:
        return HuntState.LIVE
    else:
        return HuntState.PREHUNT
