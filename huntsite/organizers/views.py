import json

from django.shortcuts import render

from huntsite.puzzles.models import Guess, GuessEvaluation, Puzzle, Solve
from huntsite.users.utils import organizer_required


@organizer_required
def organizer_dashboard_view(request):
    """View for hunt organizers to see solves and guesses."""

    recent_solves = (
        Solve.objects.select_related("user").select_related("puzzle").order_by("-created_at")[:200]
    )
    recent_guesses = (
        Guess.objects.select_related("user").select_related("puzzle").order_by("-created_at")[:200]
    )
    puzzles = (
        Puzzle.objects.with_solve_stats("num_solves", is_secret=False)
        .with_solve_stats("num_secret_solves", is_secret=True)
        .with_guess_stats("num_incorrect_guesses", filter_evaluations=(GuessEvaluation.INCORRECT,))
        .all()
    )

    context = {
        "recent_solves_json": json.dumps([solve.to_dict() for solve in recent_solves]),
        "recent_guesses_json": json.dumps([guess.to_dict() for guess in recent_guesses]),
        "puzzles": puzzles,
    }

    return render(request, "organizer_dashboard.html", context)


# Create your views here.
