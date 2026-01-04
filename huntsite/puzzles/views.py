import base64
from dataclasses import asdict, dataclass
import json
from typing import Self

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.template.response import TemplateResponse
from django.views.decorators.http import require_http_methods, require_POST, require_safe
from loguru import logger

from huntsite.content.models import StoryContent
from huntsite.core.sessions import get_time_travel_at
from huntsite.core.utils import HuntState
from huntsite.puzzles.forms import GuessForm
from huntsite.puzzles.models import (
    GuessEvaluation,
    Puzzle,
    PuzzleType,
    Solve,
)
import huntsite.puzzles.services as puzzle_services
from huntsite.users.utils import is_supertester, is_tester, supertester_required


@require_safe
def puzzle_list(request):
    """View to display a list of all puzzles."""

    queryset = Puzzle.objects.with_visibility_for(request.user, as_of=request.effective_now)

    if request.hunt_state < HuntState.ENDED and request.user.is_authenticated:
        queryset = queryset.with_user_solves(request.user)

    puzzles = list(queryset)
    puzzle_stats_by_id = {}
    if request.hunt_state >= HuntState.ENDED:
        puzzle_stats_by_id = puzzle_services.puzzle_stats_calculate(puzzles)

    # story content
    story_content = StoryContent.get_solo()

    context = {
        "story_content": story_content,
        "feeder_spine": tuple((PuzzleType.FEEDER.value, day) for day in range(1, 25)),
        "meta_spine": tuple((PuzzleType.META.value, meta_index) for meta_index in range(1, 5)),
        "supermeta_key": (PuzzleType.SUPERMETA.value,),
        "secret_meta_key": (PuzzleType.SECRET_META.value,),
        "puzzles_map": {puzzle.natural_key: puzzle for puzzle in puzzles},
        "puzzle_stats_by_id": puzzle_stats_by_id,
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

    if is_supertester(request.user):
        queryset = Puzzle.objects.all()
    else:
        queryset = Puzzle.objects.filter_visible_for(request.user, as_of=request.effective_now)

    if request.method == "GET":
        queryset = (
            queryset.with_errata()
            .with_clipboard_data()
            .with_external_links()
            .with_canned_hints(as_of=request.effective_now)
            .with_intermediate_answers()
        )
        puzzle = get_object_or_404(queryset, slug=slug)

        is_solved = Solve.objects.filter(
            puzzle=puzzle, user=request.user, is_secret=False
        ).exists()
        is_solved_secret = Solve.objects.filter(
            puzzle=puzzle, user=request.user, is_secret=True
        ).exists()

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
            "is_solved": is_solved,
            "is_solved_secret": is_solved_secret,
            "guesses_available_count": puzzle_services.guess_get_available_count(
                puzzle, request.user
            ),
            "form": GuessForm(slug=slug),
        }

        context |= past_guesses_context(puzzle=puzzle, user=request.user, page_number=1)

        # Secret Discord link
        if puzzle.is_secret_meta and settings.DISCORD_SECRET_SERVER_LINK:
            context["DISCORD_SECRET_SERVER_LINK"] = settings.DISCORD_SECRET_SERVER_LINK

        if (
            puzzle.is_supermeta
            and request.user.puzzle_state.has_secret_meta_solved
            and not request.user.puzzle_state.has_supermeta_secret_solved
        ):
            context["secret_meta_puzzle"] = Puzzle.objects.get(puzzle_type=PuzzleType.SECRET_META)

        return TemplateResponse(request, "puzzle_detail.html", context)

    elif request.method == "POST":
        puzzle = get_object_or_404(queryset, slug=slug)

        # Submission to answer checker
        context = {"puzzle": puzzle}
        form = GuessForm(request.POST, slug=slug)
        success = False
        form_is_valid = form.is_valid()
        if form_is_valid:
            try:
                guess_text = form.cleaned_data["guess"]
                guess_result = puzzle_services.guess_submit(puzzle, request.user, guess_text)
                success = True
            except Exception:
                payload = dict(request.POST.copy())
                if "csrfmiddlewaretoken" in payload:
                    del payload["csrfmiddlewaretoken"]
                logger.exception(
                    f"Team '{request.user.team_name}' ({request.user.username}) encountered "
                    f"an error submitting guess for puzzle {puzzle}.",
                    event="guess_submit_exception",
                    user=request.user,
                    puzzle=puzzle,
                    puzzle_key=puzzle.natural_key,
                    puzzle_type=puzzle.puzzle_type,
                    guess_text=form.cleaned_data.get("guess"),
                    payload=payload,
                )
        else:
            payload = dict(request.POST.copy())
            if "csrfmiddlewaretoken" in payload:
                del payload["csrfmiddlewaretoken"]
            logger.error(
                f"Team '{request.user.team_name}' ({request.user.username}) submitted "
                f"invalid guess for puzzle {puzzle}.",
                event="guess_invalid",
                user=request.user,
                puzzle=puzzle,
                puzzle_key=puzzle.natural_key,
                puzzle_type=puzzle.puzzle_type,
                form_errors=form.errors,
                payload=payload,
            )

        # Start with generic error outputs and overwrite on success
        should_reset_form = False
        evaluation_message = (
            "Sorry, something went wrong with the answer checker! "
            "Hunt organizers have been notified."
        )
        guesses_available_count: int | None = None

        if success:
            context["guess_result"] = guess_result
            evaluation_message = guess_result.message
            guesses_available_count = guess_result.guesses_available_count

            should_reset_form = guess_result.evaluation not in {
                puzzle_services.ALREADY_SUBMITTED,
                puzzle_services.RATE_LIMIT_EXCEEDED,
                puzzle_services.NOT_READY,
                puzzle_services.EMPTY,
                puzzle_services.NORMALIZED_IS_EMPTY,
            }

            # If puzzle is a meta or secret meta, show post_story_content on solve
            if guess_result.evaluation == GuessEvaluation.CORRECT and puzzle.puzzle_type in (
                PuzzleType.META,
                PuzzleType.SECRET_META,
            ):
                context["post_story_content"] = puzzle.render_post_story_content()
            # If unlocked supermeta, add a message with link to supermeta
            if guess_result.unlocked_supermeta:
                try:
                    context["supermeta"] = Puzzle.objects.get(puzzle_type=PuzzleType.SUPERMETA)
                except Puzzle.DoesNotExist:
                    logger.exception(
                        "Supermeta puzzle unlock reported, but no supermeta puzzle exists.",
                        event="supermeta_missing",
                    )
            # If unlocked secret meta, add a message with link to secret meta
            if guess_result.unlocked_secret_meta:
                try:
                    context["secret_meta"] = Puzzle.objects.get(puzzle_type=PuzzleType.SECRET_META)
                except Puzzle.DoesNotExist:
                    logger.exception(
                        "Secret meta puzzle unlock reported, but no secret meta puzzle exists.",
                        event="secret_meta_missing",
                    )
        elif not form_is_valid and form.has_error("guess", code="required"):
            # This case happens if user submits a bunch of whitespace only
            evaluation_message = puzzle_services.GUESS_RESPONSE_DEFAULT_MESSAGES[
                puzzle_services.EMPTY
            ]

        if guesses_available_count is None:
            guesses_available_count = puzzle_services.guess_get_available_count(
                puzzle, request.user
            )

        context["evaluation_message"] = evaluation_message
        context["guesses_available_count"] = guesses_available_count

        context |= past_guesses_context(puzzle=puzzle, user=request.user, page_number=1)

        response = render(request, "puzzle_detail.html#guess_results", context)
        if should_reset_form:
            response["HX-Trigger"] = json.dumps({"guess-form:reset": True})
        return response


GUESSES_PER_PAGE = 10


def past_guesses_context(puzzle, user, page_number: str | int):
    guesses = puzzle_services.guess_list_for_puzzle_and_user(
        puzzle=puzzle,
        user=user,
    )
    paginator = Paginator(guesses, GUESSES_PER_PAGE)
    page_obj = paginator.get_page(page_number)
    filler_rows = max(0, paginator.per_page - len(page_obj.object_list))
    context = {
        "guesses_paginator": paginator,
        "guesses_page_obj": page_obj,
        "guesses_filler_rows": range(filler_rows),
    }
    return context


@login_required
@require_safe
def puzzle_past_guesses_partial(request, slug: str):
    """Partial view to return past guesses for a puzzle."""
    if is_supertester(request.user):
        queryset = Puzzle.objects.all()
    else:
        queryset = Puzzle.objects.filter_visible_for(request.user, as_of=request.effective_now)
    puzzle = get_object_or_404(queryset, slug=slug)

    context = {"puzzle": puzzle}
    context |= past_guesses_context(
        puzzle=puzzle,
        user=request.user,
        page_number=request.GET.get("page", 1),
    )
    return render(request, "puzzle_detail.html#past_guesses", context)


@dataclass
class ClientSideIntermediateAnswer:
    answer: str
    message: str
    label: str


@dataclass
class ClientSideAnswerData:
    answer: str
    secret_answer: str | None = None
    intermediate_answers: tuple[ClientSideIntermediateAnswer, ...] = tuple()

    @classmethod
    def from_puzzle(cls, puzzle: Puzzle) -> Self:
        return cls(
            answer=puzzle.answer,
            secret_answer=puzzle.secret_answer if puzzle.secret_answer else None,
            intermediate_answers=tuple(
                ClientSideIntermediateAnswer(
                    answer=ia.answer,
                    message=ia.message,
                    label=ia.label,
                )
                for ia in puzzle.intermediate_answers.all()
            ),
        )

    @staticmethod
    def _encode(value: str) -> str:
        return base64.b64encode(value.encode()).decode()

    def dumps(self) -> str:
        return json.dumps(
            {
                "answer": self._encode(self.answer),
                "secret_answer": self._encode(self.secret_answer) if self.secret_answer else None,
                "intermediate_answers": [
                    {k: self._encode(v) for k, v in asdict(intermediate).items()}
                    for intermediate in self.intermediate_answers
                ],
            }
        )


def puzzle_detail_clientside(request, slug: str):
    """Puzzle detail view with clientside answer checker, for after hunt has ended."""

    # Allow all users to see all puzzles after hunt ended
    queryset = Puzzle.objects.all()

    if request.method == "GET":
        queryset = (
            queryset.with_errata()
            .with_clipboard_data()
            .with_external_links()
            .with_canned_hints(
                as_of=get_time_travel_at(request.session) if is_tester(request.user) else None
            )
        )
        puzzle = get_object_or_404(queryset, slug=slug)
        puzzle_stats = puzzle_services.puzzle_stats_calculate([puzzle])[puzzle.id]
        # Base64-encode the answers so they're not in plaintext in the HTML source
        answer_data = ClientSideAnswerData.from_puzzle(puzzle)
        context = {
            "puzzle": puzzle,
            "answer_data": answer_data.dumps(),
            "puzzle_stats": puzzle_stats,
        }
        if puzzle.is_meta or puzzle.is_secret_meta:
            context["post_story_content"] = puzzle.render_post_story_content()
        if puzzle.is_supermeta:
            try:
                context["secret_meta_puzzle"] = Puzzle.objects.get(
                    puzzle_type=PuzzleType.SECRET_META
                )
            except Puzzle.DoesNotExist:
                logger.exception(
                    "Supermeta puzzle view attempted, but no secret meta puzzle exists.",
                    event="secret_meta_missing",
                )
        return TemplateResponse(request, "puzzle_detail.html", context)

    elif request.method == "POST":
        raise PermissionDenied


@require_safe
def puzzle_solution(request, slug: str):
    if not is_supertester(request.user) and request.hunt_state < HuntState.ENDED:
        raise Http404

    puzzle = get_object_or_404(Puzzle, slug=slug)
    puzzle_stats = puzzle_services.puzzle_stats_calculate([puzzle])[puzzle.id]
    context = {
        "puzzle": puzzle,
        "puzzle_stats": puzzle_stats,
    }
    return TemplateResponse(request, "puzzle_solution.html", context)


@login_required
@require_safe
def notification_supermeta_unlocked(request):
    """View to return supermeta unlocked notification partial."""
    if not request.user.puzzle_state.has_supermeta_unlocked:
        logger.error(
            f"User '{request.user.username}' attempted to access supermeta info without unlock.",
            event="supermeta_info_unauthorized",
            user=request.user,
        )
        return HttpResponse(status=204)
    puzzle = get_object_or_404(Puzzle, puzzle_type=PuzzleType.SUPERMETA)
    context = {
        "url": puzzle.get_absolute_url(),
        "symbol": puzzle.symbol,
        "title": puzzle.title,
    }
    return render(request, "partials/puzzle_state_notifications.html#supermeta_unlocked", context)


@login_required
@require_safe
def notification_secret_meta_unlocked(request):
    """View to return secret meta unlocked notification partial."""
    if not request.user.puzzle_state.has_secret_meta_unlocked:
        logger.error(
            f"User '{request.user.username}' attempted to access secret meta info without unlock.",
            event="secret_meta_info_unauthorized",
            user=request.user,
        )
        return HttpResponse(status=204)
    puzzle = get_object_or_404(Puzzle, puzzle_type=PuzzleType.SECRET_META)
    context = {
        "url": puzzle.get_absolute_url(),
        "symbol": puzzle.symbol,
        "title": puzzle.title,
    }
    return render(
        request, "partials/puzzle_state_notifications.html#secret_meta_unlocked", context
    )


## TESTSOLVING


@supertester_required
@require_POST
def supermeta_toggle_unlock(request):
    state = puzzle_services.supermeta_toggle_unlock(request.user)
    msg = f"Supermeta unlock state toggled to {state.has_supermeta_unlocked}."
    messages.info(request, msg)
    response = HttpResponse(msg)
    response["HX-Refresh"] = "true"
    return response


@supertester_required
@require_POST
def discovered_secrets_toggle_status(request):
    state = puzzle_services.discovered_secrets_toggle(request.user)
    msg = f"Discovered secrets toggle state toggled to {state.has_discovered_secrets}."
    messages.info(request, msg)
    response = HttpResponse(msg)
    response["HX-Refresh"] = "true"
    return response


@supertester_required
@require_POST
def secret_meta_toggle_unlock(request):
    state = puzzle_services.secret_meta_toggle_unlock(request.user)
    msg = f"Secret meta unlock state toggled to {state.has_secret_meta_unlocked}."
    messages.info(request, msg)
    response = HttpResponse(msg)
    response["HX-Refresh"] = "true"
    return response


@supertester_required
@require_POST
def secret_meta_toggle_solved(request):
    state = puzzle_services.secret_meta_toggle_solved(request.user)
    msg = f"Secret meta solved state toggled to {state.has_secret_meta_solved}."
    messages.info(request, msg)
    response = HttpResponse(msg)
    response["HX-Refresh"] = "true"
    return response
