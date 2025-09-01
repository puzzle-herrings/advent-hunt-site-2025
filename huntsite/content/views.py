from django.http import Http404
from django.template.response import TemplateResponse
from django.views.decorators.http import require_safe

from huntsite.content import models
from huntsite.puzzles import models as puzzle_models


@require_safe
def home_page(request):
    content = models.StoryContent.get_solo()
    return TemplateResponse(request, "home.html", {"content": content})


@require_safe
def about_page(request):
    entries = models.AboutEntry.objects.all().order_by("order_by")
    context = {
        "entries": entries,
    }
    return TemplateResponse(request, "about.html", context)


@require_safe
def attributions_page(request):
    entries = models.AttributionsEntry.objects.all().order_by("order_by")
    puzzles = (
        puzzle_models.Puzzle.available.with_calendar_entry()
        .with_attributions_entry()
        .all()
        .order_by("calendar_entry__day")
    )
    context = {
        "entries": entries,
        "puzzles": puzzles,
    }
    return TemplateResponse(request, "attributions.html", context)


@require_safe
def updates_page(request):
    entries = models.UpdateEntry.objects.all().order_by("-published_at")
    context = {
        "entries": entries,
    }
    return TemplateResponse(request, "updates.html", context)


@require_safe
def wrapup_page(request):
    entry = models.WrapupEntry.get_solo()
    if not entry.is_available_at(request.effective_now):
        raise Http404

    context = {
        "entry": entry,
    }
    return TemplateResponse(request, "wrapup.html", context)
