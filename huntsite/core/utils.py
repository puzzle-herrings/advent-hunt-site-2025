from functools import wraps

from django.conf import settings
from django.contrib.auth.decorators import login_required

from huntsite.core.enums import HuntState


def get_hunt_state(now):
    """Determine curent hunt state."""
    if now >= settings.HUNT_IS_ENDED_DATETIME:
        return HuntState.ENDED
    elif now >= settings.HUNT_IS_LIVE_DATETIME:
        return HuntState.LIVE
    else:
        return HuntState.PREHUNT


def login_required_before_hunt_ended(view_func):
    """Decorator to require login before hunt is ended."""
    login_required_view = login_required(view_func)

    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if request.hunt_state < HuntState.ENDED:
            return login_required_view(request, *args, **kwargs)
        else:
            return view_func(request, *args, **kwargs)

    return _wrapped_view
