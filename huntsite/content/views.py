from django.conf import settings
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
    entries = models.AboutEntry.objects.all()
    context = {
        "entries": entries,
    }
    return TemplateResponse(request, "about.html", context)


@require_safe
def attributions_page(request):
    if not settings.ATTRIBUTIONS_PAGE_ENABLED:
        raise Http404

    entries = models.AttributionsEntry.objects.all()
    puzzles = (
        puzzle_models.Puzzle.objects.filter_visible_for(request.user)
        .filter(attributions_entry__isnull=False)
        .with_attributions_entry()
        .all()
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
