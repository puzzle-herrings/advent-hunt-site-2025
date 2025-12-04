import json

from django.shortcuts import render
from django.utils.decorators import method_decorator
from django_filters.views import FilterView
from django_tables2.views import SingleTableMixin

from huntsite.organizers.filters import OrganizerGuessFilter, OrganizerSolveFilter
from huntsite.organizers.tables import OrganizerGuessTable, OrganizerSolveTable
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


class OrganizerTableViewMixin:
    page_size_default = 20
    page_size_options = (20, 50, 100)

    def get_page_size(self):
        try:
            size = int(self.request.GET.get("page_size", self.page_size_default))
        except (TypeError, ValueError):
            size = self.page_size_default
        if size not in self.page_size_options:
            size = self.page_size_default
        return size

    def get_table_pagination(self, table):
        return {"per_page": self.get_page_size()}

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_size"] = self.get_page_size()
        context["page_size_options"] = self.page_size_options
        return context


@method_decorator(organizer_required, name="dispatch")
class OrganizerSolveListView(OrganizerTableViewMixin, SingleTableMixin, FilterView):
    """Full solves table for organizers."""

    table_class = OrganizerSolveTable
    filterset_class = OrganizerSolveFilter
    template_name = "organizer_all_solves.html"
    table_pagination = {"per_page": 100}
    extra_context = {"page_title": "All solves"}

    def get_queryset(self):
        return (
            Solve.objects.select_related("user").select_related("puzzle").order_by("-created_at")
        )


@method_decorator(organizer_required, name="dispatch")
class OrganizerGuessListView(OrganizerTableViewMixin, SingleTableMixin, FilterView):
    """Full guesses table for organizers."""

    table_class = OrganizerGuessTable
    filterset_class = OrganizerGuessFilter
    template_name = "organizer_all_guesses.html"
    table_pagination = {"per_page": 100}
    extra_context = {"page_title": "All guesses"}

    def get_queryset(self):
        return (
            Guess.objects.select_related("user").select_related("puzzle").order_by("-created_at")
        )
