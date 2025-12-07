from django.conf import settings
from django.contrib.sites.shortcuts import get_current_site

from huntsite.content.models import WrapupEntry
from huntsite.core.forms import TimeTravelForm
from huntsite.core.utils import HuntState
from huntsite.users.utils import is_tester


def time_travel(request):
    context = {}
    context["effective_now"] = request.effective_now
    # Only testers can time travel
    if is_tester(request.user):
        time_traveling_at = request.time_traveling_at
        if time_traveling_at:
            form = TimeTravelForm(
                {
                    "date": time_traveling_at.strftime("%Y-%m-%d"),
                    "time": time_traveling_at.strftime("%H:%M"),
                }
            )
        else:
            form = TimeTravelForm()
        context["time_traveling_at"] = time_traveling_at
        context["time_travel_form"] = form
    return context


def hunt_state(request):
    """Context processor to set the hunt state."""
    context = {
        "HuntState": HuntState,
        "hunt_state": request.hunt_state,
    }
    if is_tester(request.user):
        context["HUNT_IS_LIVE_DATETIME"] = settings.HUNT_IS_LIVE_DATETIME
        context["HUNT_IS_ENDED_DATETIME"] = settings.HUNT_IS_ENDED_DATETIME
    if request.hunt_state >= HuntState.ENDED:
        wrapup_entry = WrapupEntry.get_solo()
        context["wrapup_is_available"] = wrapup_entry.is_available_at(request.effective_now)
    return context


def canonical(request):
    """Add canonical URL for the current page. Used to populate rel="canonical" meta tag."""
    site = get_current_site(request)
    return {"CANONICAL_URL": f"https://{site.domain}{request.path}"}


def meta(request):
    """Context processor to add the HTML metadata information from settings to the context."""
    return {
        "META_TITLE": settings.META_TITLE,
        "META_DESCRIPTION": settings.META_DESCRIPTION,
        "META_AUTHOR": settings.META_AUTHOR,
        "META_KEYWORDS": settings.META_KEYWORDS,
        "META_OG_IMAGE": settings.META_OG_IMAGE,
        "META_OG_IMAGE_PREHUNT": settings.META_OG_IMAGE_PREHUNT,
    }


def announcement_message(request):
    """Context processor to add the announcement message to the context."""
    return {"ANNOUNCEMENT_MESSAGE": settings.ANNOUNCEMENT_MESSAGE}


def discord_server_link(request):
    """Context processor to add the discord server links to the context."""
    return {
        "DISCORD_SERVER_LINK": settings.DISCORD_SERVER_LINK,
        "DISCORD_SECRET_SERVER_LINK": settings.DISCORD_SECRET_SERVER_LINK,
    }
