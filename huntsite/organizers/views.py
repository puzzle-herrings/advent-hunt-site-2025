from collections import defaultdict
from dataclasses import dataclass
import datetime
import json

from django.db.models import Count, Max
from django.http import QueryDict
from django.shortcuts import render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django_filters.views import FilterView
from django_tables2.views import SingleTableMixin
from loguru import logger

from huntsite.organizers.filters import OrganizerGuessFilter, OrganizerSolveFilter
from huntsite.organizers.tables import OrganizerGuessTable, OrganizerSolveTable
from huntsite.puzzles.models import Guess, GuessEvaluation, Puzzle, PuzzleType, Solve
from huntsite.puzzles.services import puzzle_stats_calculate, team_stats_calculate
from huntsite.users.models import PastTester, User
from huntsite.users.utils import organizer_required

# Sentinel timestamp used for deterministic sorting when a team has no guesses.
SENTINEL_TS = datetime.datetime.min.replace(tzinfo=datetime.timezone.utc)


@organizer_required
def organizer_dashboard_view(request):
    """View for hunt organizers to see solves and guesses."""

    puzzles = list(Puzzle.objects.order_by("order_by"))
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
    secret_meta = next((p for p in puzzles if p.is_secret_meta), None)
    if secret_meta:
        secret_conversion_chart_data.append(
            {
                "puzzle": "",
                "puzzle_title": "-",
                "secret_conversion_rate": None,
                "order_by": secret_meta.order_by,
            }
        )
    else:
        logger.error(
            "No secret meta puzzle found for organizer dashboard view.",
            event="secret_meta_missing",
        )

    team_stats = team_stats_calculate()

    context = {
        "team_stats": team_stats,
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


@dataclass
class SideQuestDashboardEntry:
    team: User
    feeder_solve_count: int
    intermediate_guesses: list[Guess]
    intermediate_guesses_count: int
    latest_guess_timestamp: datetime.datetime | None
    has_solved: bool
    secret_meta_id: int

    @property
    def guesses_url(self) -> str:
        """Link to the organizer guesses table filtered to this team/meta."""

        query_params = QueryDict("", mutable=True)
        query_params["team"] = self.team.team_name
        query_params["puzzle"] = str(self.secret_meta_id)
        query_params["participant_type"] = (
            OrganizerGuessFilter.PARTICIPANT
            if self.team.is_participant
            else OrganizerGuessFilter.NONPARTICIPANT
        )
        base_url = reverse("organizer_guesses")
        query_string = query_params.urlencode()
        return f"{base_url}?{query_string}" if query_string else base_url


@organizer_required
def side_quest_dashboard_view(request):
    """View for hunt organizers to see Side Quest progress."""

    context = {}

    secret_meta = Puzzle.objects.filter(puzzle_type=PuzzleType.SECRET_META).first()
    if not secret_meta:
        logger.error(
            "No secret metapuzzle found for Side Quest Dashboard view.",
            event="secret_meta_missing",
        )
        context["participant_entries"] = []
        context["past_tester_entries"] = []
        context["total_intermediate_answers"] = 0
        return render(request, "organizer_side_quest_dashboard.html", context)
    context["secret_meta"] = secret_meta

    teams = (
        User.objects.select_related("puzzle_state")
        .filter(is_participant=True)
        .filter(puzzle_state__has_secret_meta_unlocked=True)
    )
    past_testers = PastTester.objects.select_related("puzzle_state").filter(
        puzzle_state__has_secret_meta_unlocked=True
    )

    # Count secret feeder solves
    feeder_solve_counts_by_team = {
        record["user"]: record["count"]
        for record in (
            Solve.objects.filter(
                puzzle__puzzle_type=PuzzleType.FEEDER,
                is_secret=True,
            )
            .values("user")
            .annotate(count=Count("user"))
        )
    }

    # Get intermediate guesses for teams and past testers
    intermediate_guesses = Guess.objects.filter(
        puzzle=secret_meta, evaluation=GuessEvaluation.INTERMEDIATE
    )
    intermediate_guesses_by_team = defaultdict(list)
    for guess in intermediate_guesses:
        intermediate_guesses_by_team[guess.user_id].append(guess)

    # Get timestamp of most recent guess for each team
    latest_guess_timestamp_by_team = {
        row["user"]: row["latest_created_at"]
        for row in Guess.objects.filter(puzzle=secret_meta)
        .values("user")
        .annotate(latest_created_at=Max("created_at"))
    }

    for context_key, queryset in [
        ("participant", teams),
        ("past_tester", past_testers),
    ]:
        entries = sorted(
            (
                SideQuestDashboardEntry(
                    team=team,
                    feeder_solve_count=feeder_solve_counts_by_team.get(team.id, 0),
                    intermediate_guesses=intermediate_guesses_by_team[team.id],
                    intermediate_guesses_count=len(intermediate_guesses_by_team[team.id]),
                    latest_guess_timestamp=latest_guess_timestamp_by_team.get(team.id, None),
                    has_solved=team.puzzle_state.has_secret_meta_solved,
                    secret_meta_id=secret_meta.id,
                )
                for team in queryset
            ),
            key=lambda entry: (
                not entry.has_solved,
                -entry.intermediate_guesses_count,
                entry.latest_guess_timestamp or SENTINEL_TS,
                entry.team.team_name_compare,
            ),
        )
        context[f"{context_key}_entries"] = entries

    context["total_secret_feeders"] = Puzzle.objects.filter(
        puzzle_type=PuzzleType.FEEDER, secret_answer__gt=""
    ).count()
    context["total_intermediate_answers"] = secret_meta.intermediate_answers.count()

    return render(request, "organizer_side_quest_dashboard.html", context)
