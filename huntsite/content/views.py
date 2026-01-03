from django.conf import settings
from django.http import Http404
from django.template.response import TemplateResponse
from django.views.decorators.http import require_safe

from huntsite.content import models
from huntsite.core.enums import HuntState
from huntsite.core.utils import login_required_before_hunt_ended
from huntsite.puzzles import models as puzzle_models
from huntsite.users.utils import is_organizer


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


@login_required_before_hunt_ended
def victory_page(request):
    """View to display the victory page."""
    if not (
        request.hunt_state >= HuntState.ENDED
        or request.user.puzzle_state.has_supermeta_solved
        or is_organizer(request.user)
    ):
        raise Http404
    story_content = models.StoryContent.get_solo()
    context = {
        "is_secret": False,
        "title": "Victory",
        "header": "You've figured out what the penguins want!",
        "render_fn": story_content.render_victory_story,
    }
    return TemplateResponse(request, "victory.html", context)


@login_required_before_hunt_ended
def secret_victory_page(request):
    """View to display the secret victory page."""
    if not (
        request.hunt_state >= HuntState.ENDED
        or request.user.puzzle_state.has_supermeta_secret_solved
        or is_organizer(request.user)
    ):
        raise Http404
    story_content = models.StoryContent.get_solo()
    context = {
        "is_secret": True,
        "title": "Secret Ending",
        "header": "You've uncovered the secret plot!",
        "render_fn": story_content.render_secret_victory_story,
    }
    return TemplateResponse(request, "victory.html", context)


@require_safe
def wrapup_page(request):
    entry = models.WrapupEntry.get_solo()
    if not entry.is_available_at(request.effective_now):
        raise Http404

    context = {
        "entry": entry,
    }
    return TemplateResponse(request, "wrapup.html", context)
