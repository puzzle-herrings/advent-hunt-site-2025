from textwrap import dedent

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpResponse
from django.shortcuts import redirect
from django.template.response import TemplateResponse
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


@tester_required
@require_POST
def time_travel(request):
    """View to allow users to time travel."""
    form = TimeTravelForm.TimeTravelForm(request.POST)
    if form.is_valid():
        logger.success(
            f"User {request.user} is time traveling to {form.cleaned_data['time_travel_to']}."
        )
        time_travel_to = form.cleaned_data["time_travel_to"]
        logger.info(f"Time traveling to: {time_travel_to}")
        sessions.set_time_travel_at(request, time_travel_to)
        messages.success(request, "Time travel successful.")
        response = HttpResponse("Traveling through time...")
        response["HX-Refresh"] = "true"
        return response
    else:
        return redirect("server_error")


@tester_required
@require_POST
def time_travel_reset(request):
    """View to allow users to reset their time travel."""
    sessions.set_time_travel_at(request, None)
    messages.success(request, "Returned to the present.")
    response = HttpResponse("Traveling through time...")
    response["HX-Refresh"] = "true"
    return response
