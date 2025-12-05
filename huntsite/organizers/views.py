import json

from django.http import QueryDict
from django.shortcuts import render
from django.utils.decorators import method_decorator
from django_filters.views import FilterView
from django_tables2.views import SingleTableMixin
from loguru import logger

from huntsite.organizers.filters import OrganizerGuessFilter, OrganizerSolveFilter
from huntsite.organizers.tables import OrganizerGuessTable, OrganizerSolveTable
from huntsite.puzzles.models import Guess, Puzzle, Solve
from huntsite.puzzles.services import puzzle_stats_calculate
from huntsite.users.utils import organizer_required


@organizer_required
def organizer_dashboard_view(request):
    """View for hunt organizers to see solves and guesses."""

    puzzles = list(Puzzle.objects.order_by("order_by"))
    try:
        secret_meta = [p for p in puzzles if p.is_secret_meta][0]
    except IndexError:
        logger.exception(
            "No secret meta puzzle found for organizer dashboard view.",
            event="secret_meta_missing",
        )
        secret_meta = None
    puzzle_stats_by_id = puzzle_stats_calculate(puzzles)

    solves_chart_data = [
        {
            "puzzle": puzzle.symbol_text,
            "puzzle_title": puzzle.title,
            "num_solves": puzzle_stats_by_id[puzzle.id].num_solves,
            "order_by": puzzle.order_by,
        }
        for puzzle in puzzles
    ]
    guess_accuracy_chart_data = [
        {
            "puzzle": puzzle.symbol_text,
            "puzzle_title": puzzle.title,
            "guess_accuracy": puzzle_stats_by_id[puzzle.id].num_solves
            / (
                puzzle_stats_by_id[puzzle.id].num_solves
                + puzzle_stats_by_id[puzzle.id].num_incorrect_guesses
            )
            if (
                puzzle_stats_by_id[puzzle.id].num_solves
                + puzzle_stats_by_id[puzzle.id].num_incorrect_guesses
            )
            > 0
            else None,
            "order_by": puzzle.order_by,
        }
        for puzzle in puzzles
    ]
    secret_solves_chart_data = [
        {
            "puzzle": puzzle.symbol_text,
            "puzzle_title": puzzle.title,
            "num_secret_solves": puzzle_stats_by_id[puzzle.id].num_secret_solves
            if puzzle.secret_answer
            else puzzle_stats_by_id[puzzle.id].num_solves,
            "order_by": puzzle.order_by,
        }
        for puzzle in puzzles
        if puzzle.secret_answer or puzzle.is_secret_meta
    ]
    secret_conversion_chart_data = [
        {
            "puzzle": puzzle.symbol_text,
            "puzzle_title": puzzle.title,
            "secret_conversion_rate": puzzle_stats_by_id[puzzle.id].num_secret_solves
            / puzzle_stats_by_id[puzzle.id].num_any_solves
            if puzzle_stats_by_id[puzzle.id].num_any_solves > 0
            else None,
            "order_by": puzzle.order_by,
        }
        for puzzle in puzzles
        if puzzle.secret_answer
    ]
    # Add padding for secret meta for alignment
    if secret_meta:
        secret_conversion_chart_data.append(
            {
                "puzzle": "",
                "puzzle_title": "-",
                "secret_conversion_rate": None,
                "order_by": secret_meta.order_by,
            }
        )

    context = {
        "puzzles": puzzles,
        "puzzle_stats_by_id": puzzle_stats_by_id,
        "solves_chart_data": json.dumps(solves_chart_data),
        "guess_accuracy_chart_data": json.dumps(guess_accuracy_chart_data),
        "secret_solves_chart_data": json.dumps(secret_solves_chart_data),
        "secret_conversion_chart_data": json.dumps(secret_conversion_chart_data),
    }

    return render(request, "organizer_dashboard.html", context)


class OrganizerTableViewMixin:
    page_size_default = 20
    page_size_options = (20, 50, 100)
    participant_filter_param = "participant_type"
    participant_default_value = "participant"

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

    def get_filterset_kwargs(self, filterset_class):
        kwargs = super().get_filterset_kwargs(filterset_class)
        data = kwargs.get("data")
        if not data or not data.get(self.participant_filter_param):
            kwargs["data"] = self._ensure_participant_default(data)
        return kwargs

    def _ensure_participant_default(self, data):
        if data is None:
            qd = QueryDict("", mutable=True)
        elif isinstance(data, QueryDict):
            qd = data.copy()
        else:
            qd = QueryDict("", mutable=True)
            if hasattr(data, "lists"):
                for key, values in data.lists():
                    qd.setlist(key, list(values))
            else:
                for key, value in data.items():
                    if isinstance(value, (list, tuple)):
                        qd.setlist(key, list(value))
                    else:
                        qd[key] = value
        qd[self.participant_filter_param] = self.participant_default_value
        return qd


@method_decorator(organizer_required, name="dispatch")
class OrganizerSolveListView(OrganizerTableViewMixin, SingleTableMixin, FilterView):
    """Full solves table for organizers."""

    table_class = OrganizerSolveTable
    filterset_class = OrganizerSolveFilter
    template_name = "organizer_all_solves.html"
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
    extra_context = {"page_title": "All guesses"}

    def get_queryset(self):
        return (
            Guess.objects.select_related("user").select_related("puzzle").order_by("-created_at")
        )
