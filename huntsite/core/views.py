from textwrap import dedent

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.templatetags.static import static
from django.views.decorators.http import require_POST, require_safe
from loguru import logger

from huntsite.core import sessions
from huntsite.core.forms import TimeTravelForm
from huntsite.users.utils import tester_required

_ROBOTS_TXT_DISALLOW_ALL = dedent(
    """\
    User-agent: *
    Disallow: /
    """
)


@require_safe
def favicon_redirect(request):
    response = HttpResponseRedirect(static("icons/calendar-light-on-dark/favicon.ico"))
    response["Cache-Control"] = "public, max-age=86400"
    return response


@require_safe
def health(request):
    return HttpResponse()


@require_safe
def robots_disallow_all(request):
    return HttpResponse(_ROBOTS_TXT_DISALLOW_ALL, content_type="text/plain")


@require_safe
def server_error(request):
    """If a redirect to a 500 server error is necessary."""
    return TemplateResponse(request, "500.html", status=500)


@staff_member_required
def trigger_server_error(request):
    """Throw a server error for testing purposes."""
    raise RuntimeError(f"Intentional server error by {request.user.username}")


@staff_member_required
def trigger_logger_error(request):
    """Log an error for testing purposes."""
    try:
        raise RuntimeError("Intentional logged error")
    except RuntimeError:
        logger.exception(
            f"Intentional logged error by {request.user.username}",
            event="intentional_error_logged",
        )
    return HttpResponse("Logged an error.")


@tester_required
@require_POST
def time_travel_set(request):
    """View to allow users to time travel."""
    form = TimeTravelForm(request.POST)
    if form.is_valid():
        time_travel_to = form.cleaned_data["time_travel_to"]
        sessions.set_time_travel_at(request.session, time_travel_to)
        messages.info(request, "Time travel successful.")
        response = HttpResponse("Traveling through time...")
        response["HX-Refresh"] = "true"
        return response
    else:
        logger.error("Time travel form data invalid", errors=form.errors)
        return HttpResponse("Invalid time travel input.", status=400)


@tester_required
@require_POST
def time_travel_reset(request):
    """View to allow users to reset their time travel."""
    sessions.set_time_travel_at(request.session, None)
    messages.info(request, "Returned to the present.")
    response = HttpResponse("Traveling through time...")
    response["HX-Refresh"] = "true"
    return response


@login_required
@require_safe
def post_hunt_survey_redirect(request):
    """View that redirects to the post-hunt survey."""
    if not settings.POST_HUNT_SURVEY_URL:
        raise Http404
    return HttpResponseRedirect(settings.POST_HUNT_SURVEY_URL)


@login_required
@require_safe
def bravo_nominations_redirect(request):
    """View that redirects to the bravo nomination link."""
    if not settings.BRAVO_NOMINATIONS_LINK:
        raise Http404
    return HttpResponseRedirect(settings.BRAVO_NOMINATIONS_LINK)
