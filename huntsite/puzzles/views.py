import base64
import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_http_methods, require_safe
from loguru import logger

from huntsite.core.sessions import get_time_travel_at
from huntsite.core.utils import HuntState
from huntsite.puzzles.forms import GuessForm
from huntsite.puzzles.models import (
    GuessEvaluation,
    Puzzle,
    PuzzleType,
)
import huntsite.puzzles.services as puzzle_services
from huntsite.users.utils import is_tester


@require_safe
def puzzle_list(request):
    """View to display a list of all puzzles."""

    queryset = Puzzle.objects.filter_visible_for(request.user, as_of=request.effective_now)

    if request.hunt_state < HuntState.ENDED:
        if request.user.is_authenticated:
            queryset = queryset.with_user_solves(request.user)
    else:
        queryset = queryset.with_solve_stats().with_guess_stats(
            annotate_name="num_incorrect_guesses",
            filter_evaluations=[GuessEvaluation.INCORRECT],
        )

    context = {
        "day_spine": list(range(1, 25)),
        "puzzles": queryset,
        "PuzzleType": PuzzleType,
    }
    return TemplateResponse(request, "puzzle_list.html", context)


@require_http_methods(["GET", "POST"])
def puzzle_detail(request, slug: str):
    if request.hunt_state < HuntState.ENDED:
        return puzzle_detail_serverside(request, slug=slug)
    else:
        return puzzle_detail_clientside(request, slug=slug)


@login_required
def puzzle_detail_serverside(request, slug: str):
    """View to display the content page of a single puzzle and take guesses."""

    queryset = Puzzle.objects.filter_visible_for(request.user, as_of=request.effective_now)

    if request.method == "GET":
        queryset = (
            queryset.with_errata()
            .with_clipboard_data()
            .with_external_links()
            .with_canned_hints(as_of=request.effective_now)
        )
        puzzle = get_object_or_404(queryset, slug=slug)

        logger.info(
            f"Team '{request.user.team_name}' ({request.user.username}) is viewing "
            f"puzzle {puzzle}.",
            event="puzzle_view",
            puzzle=puzzle.title,
            puzzle_key=puzzle.natural_key,
            puzzle_type=puzzle.puzzle_type,
        )
        context = {
            "puzzle": puzzle,
            "guesses": puzzle_services.guess_list_for_puzzle_and_user(
                puzzle=puzzle,
                user=request.user,
            ),
            "form": GuessForm(slug=slug),
        }
        return TemplateResponse(request, "puzzle_detail.html", context)

    elif request.method == "POST":
        puzzle = get_object_or_404(queryset, slug=slug)

        # Submission to answer checker
        context = {}
        form = GuessForm(request.POST, slug=slug)
        if form.is_valid():
            guess_text = form.cleaned_data["guess"]
            evaluation, message = puzzle_services.guess_submit(puzzle, request.user, guess_text)
            context["evaluation_message"] = message
            # Check for story unlock
            if evaluation == GuessEvaluation.CORRECT and hasattr(puzzle, "storyentry"):
                story_unlock_message = mark_safe(
                    """You've unlocked a new story entry: <a href="{url}">"{title}"</a>""".format(
                        url=reverse("story"),
                        title=puzzle.storyentry.title,
                    )
                )
                context["story_unlock_message"] = story_unlock_message
                messages.add_message(
                    request,
                    level=messages.INFO,
                    message=story_unlock_message,
                    extra_tags="story-unlock",
                )
        else:
            logger.error(
                f"Team '{request.user.team_name}' ({request.user.username}) submitted "
                f"invalid guess for puzzle {puzzle}: {request.POST}",
                event="guess_invalid",
                user=request.user,
                puzzle=puzzle,
                puzzle_key=puzzle.natural_key,
                puzzle_type=puzzle.puzzle_type,
                form_errors=form.errors,
                payload=request.POST,
            )
            context["evaluation_message"] = "Sorry, something went wrong!"

        all_puzzle_guesses = puzzle_services.guess_list_for_puzzle_and_user(
            puzzle=puzzle,
            user=request.user,
        )
        context["guesses"] = all_puzzle_guesses
        return render(request, "partials/puzzle_guess_list.html", context)


def puzzle_detail_clientside(request, slug: str):
    """Puzzle detail view with clientside answer checker, for after hunt has ended."""

    queryset = Puzzle.objects.filter_visible_for(request.user, as_of=request.effective_now)

    if request.method == "GET":
        queryset = (
            queryset.with_errata()
            .with_clipboard_data()
            .with_external_links()
            .with_canned_hints(
                as_of=get_time_travel_at(request) if is_tester(request.user) else None
            )
            .with_solve_stats()
            .with_guess_stats(
                annotate_name="num_incorrect_guesses",
                filter_evaluations=[GuessEvaluation.INCORRECT],
            )
        )
        puzzle = get_object_or_404(queryset, slug=slug)
        # Base64-encode the answers so they're not in plaintext in the HTML source
        answer_data = {
            "answer": base64.b64encode(puzzle.answer.encode()).decode(),
            "keep_goings": [
                base64.b64encode(ans.answer.encode()).decode()
                for ans in puzzle.intermediate_answers.all()
            ],
        }
        context = {
            "puzzle": puzzle,
            "answer_data": json.dumps(answer_data),
        }
        return TemplateResponse(request, "puzzle_detail.html", context)

    elif request.method == "POST":
        raise PermissionDenied


@require_safe
def puzzle_solution(request, slug: str):
    if not is_tester(request.user) and request.hunt_state < HuntState.ENDED:
        raise Http404

    puzzle = get_object_or_404(Puzzle, slug=slug)
    context = {
        "puzzle": puzzle,
    }
    return TemplateResponse(request, "puzzle_solution.html", context)
