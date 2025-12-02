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
        Puzzle.objects.with_solve_stats()
        .with_guess_stats("num_incorrect_guesses", filter_evaluations=(GuessEvaluation.INCORRECT,))
        .order_by("order_by")
    )

    solves_chart_data = [
        {
            "puzzle": puzzle.symbol_text,
            "puzzle_title": puzzle.title,
            "num_solves": puzzle.num_solves,
            "order_by": puzzle.order_by,
        }
        for puzzle in puzzles
    ]
    guess_accuracy_chart_data = [
        {
            "puzzle": puzzle.symbol_text,
            "puzzle_title": puzzle.title,
            "guess_accuracy": puzzle.num_solves
            / (puzzle.num_solves + puzzle.num_incorrect_guesses)
            if (puzzle.num_solves + puzzle.num_incorrect_guesses) > 0
            else None,
            "order_by": puzzle.order_by,
        }
        for puzzle in puzzles
    ]
    secret_solves_chart_data = [
        {
            "puzzle": puzzle.symbol_text,
            "puzzle_title": puzzle.title,
            "num_secret_solves": puzzle.num_secret_solves
            if puzzle.secret_answer
            else puzzle.num_solves,
            "order_by": puzzle.order_by,
        }
        for puzzle in puzzles
        if puzzle.secret_answer or puzzle.is_secret_meta
    ]
    secret_conversion_chart_data = [
        {
            "puzzle": puzzle.symbol_text,
            "puzzle_title": puzzle.title,
            "secret_conversion_rate": puzzle.num_secret_solves / puzzle.num_any_solves
            if puzzle.num_any_solves > 0
            else None,
            "order_by": puzzle.order_by,
        }
        for puzzle in puzzles
        if puzzle.secret_answer
    ]
    context = {
        "recent_solves_json": json.dumps([solve.to_dict() for solve in recent_solves]),
        "recent_guesses_json": json.dumps([guess.to_dict() for guess in recent_guesses]),
        "puzzles": puzzles,
        "solves_chart_data": json.dumps(solves_chart_data),
        "guess_accuracy_chart_data": json.dumps(guess_accuracy_chart_data),
        "secret_solves_chart_data": json.dumps(secret_solves_chart_data),
        "secret_conversion_chart_data": json.dumps(secret_conversion_chart_data),
    }

    return render(request, "organizer_dashboard.html", context)


# Create your views here.
