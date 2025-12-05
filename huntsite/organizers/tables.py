from django.http import QueryDict
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.html import format_html
import django_tables2 as tables

from huntsite.puzzles.models import Guess, GuessEvaluation, Solve


def _render_timestamp(value):
    return render_to_string("partials/timestamp.html", {"value": value, "show_seconds": True})


SOLVE_ORDER_TIEBREAK = ("-created_at", "-pk")
GUESS_ORDER_TIEBREAK = ("-created_at", "-pk")


class OrganizerFilterLinkMixin:
    filter_view_name = ""

    def _build_filter_url(self, **new_params):
        query_params = self._current_query_params()
        for key, value in new_params.items():
            if value is None:
                continue
            query_params[key] = str(value)
        query_string = query_params.urlencode()
        base_url = reverse(self.filter_view_name)
        return f"{base_url}?{query_string}" if query_string else base_url

    def _current_query_params(self):
        request = getattr(self, "request", None)
        if not request:
            return QueryDict("", mutable=True)
        params = QueryDict("", mutable=True)
        for key, values in request.GET.lists():
            if key == "page":
                continue
            params.setlist(key, values)
        return params


class OrganizerSolveTable(OrganizerFilterLinkMixin, tables.Table):
    filter_view_name = "organizer_solves"

    team = tables.Column(
        accessor="user__team_name",
        verbose_name="Team",
        order_by=("user__team_name",) + SOLVE_ORDER_TIEBREAK,
    )
    profile_link = tables.Column(
        accessor="user_id",
        verbose_name="",
        orderable=False,
    )
    puzzle = tables.Column(
        accessor="puzzle__title",
        verbose_name="Puzzle",
        order_by=("puzzle__order_by",) + SOLVE_ORDER_TIEBREAK,
    )
    puzzle_link = tables.Column(
        accessor="puzzle_id",
        verbose_name="",
        orderable=False,
    )
    solve_type = tables.Column(
        accessor="is_secret",
        verbose_name="Type",
        order_by=("is_secret",) + SOLVE_ORDER_TIEBREAK,
        attrs={"td": {"class": "has-text-centered"}, "th": {"class": "has-text-centered"}},
    )
    created_at = tables.DateTimeColumn(verbose_name="Solve time")

    class Meta:
        model = Solve
        template_name = "django-tables2/bulma.html"
        fields = ("team", "profile_link", "puzzle", "puzzle_link", "solve_type", "created_at")
        order_by = SOLVE_ORDER_TIEBREAK
        attrs = {"class": "table is-striped is-fullwidth has-sticky-header"}
        empty_text = "No solves found."

    def render_team(self, value, record):
        return format_html(
            '<a href="{}">{}</a>',
            self._build_filter_url(team=value),
            value,
        )

    def render_profile_link(self, value):
        return format_html(
            (
                '<a href="{}" target="_blank" rel="noopener noreferrer">View '
                '<i class="bi bi-box-arrow-up-right"></i></a>'
            ),
            reverse("team_detail", args=[value]),
        )

    def render_puzzle(self, value, record):
        return format_html(
            '<a href="{}">{}</a>', self._build_filter_url(puzzle=record.puzzle_id), value
        )

    def render_puzzle_link(self, value, record):
        return format_html(
            (
                '<a href="{}" target="_blank" rel="noopener noreferrer">View '
                '<i class="bi bi-box-arrow-up-right"></i></a>'
            ),
            record.puzzle.get_absolute_url(),
        )

    def render_solve_type(self, value):
        return "🔍" if value else "✅"

    def render_created_at(self, value):
        return _render_timestamp(value)


class OrganizerGuessTable(OrganizerFilterLinkMixin, tables.Table):
    filter_view_name = "organizer_guesses"

    team = tables.Column(
        accessor="user__team_name",
        verbose_name="Team",
        order_by=("user__team_name",) + GUESS_ORDER_TIEBREAK,
    )
    profile_link = tables.Column(
        accessor="user_id",
        verbose_name="",
        orderable=False,
    )
    puzzle = tables.Column(
        accessor="puzzle__title",
        verbose_name="Puzzle",
        order_by=("puzzle__order_by",) + GUESS_ORDER_TIEBREAK,
    )
    puzzle_link = tables.Column(
        accessor="puzzle_id",
        verbose_name="",
        orderable=False,
    )
    text = tables.Column(verbose_name="Guess")
    evaluation = tables.Column(
        verbose_name="Evaluation",
        order_by=("evaluation",) + GUESS_ORDER_TIEBREAK,
    )
    created_at = tables.DateTimeColumn(verbose_name="Submitted at")

    class Meta:
        model = Guess
        template_name = "django-tables2/bulma.html"
        fields = (
            "team",
            "profile_link",
            "puzzle",
            "puzzle_link",
            "text",
            "evaluation",
            "created_at",
        )
        order_by = GUESS_ORDER_TIEBREAK
        attrs = {"class": "table is-striped is-fullwidth has-sticky-header"}
        empty_text = "No guesses found."

    def render_team(self, value, record):
        return format_html(
            '<a href="{}">{}</a>',
            self._build_filter_url(team=value),
            value,
        )

    def render_profile_link(self, value):
        return format_html(
            (
                '<a href="{}" target="_blank" rel="noopener noreferrer">View '
                '<i class="bi bi-box-arrow-up-right"></i></a>'
            ),
            reverse("team_detail", args=[value]),
        )

    def render_puzzle(self, value, record):
        return format_html(
            '<a href="{}">{}</a>', self._build_filter_url(puzzle=record.puzzle_id), value
        )

    def render_puzzle_link(self, value, record):
        return format_html(
            (
                '<a href="{}" target="_blank" rel="noopener noreferrer">View '
                '<i class="bi bi-box-arrow-up-right"></i></a>'
            ),
            record.puzzle.get_absolute_url(),
        )

    def render_evaluation(self, value, record):
        label = record.label or GuessEvaluation(record.evaluation).default_label
        emoji = EVALUATION_EMOJIS.get(record.evaluation, "")
        return format_html("{} {}", emoji, label) if emoji else label

    def render_created_at(self, value):
        return _render_timestamp(value)


EVALUATION_EMOJIS = {
    GuessEvaluation.CORRECT: "✅",
    GuessEvaluation.INTERMEDIATE: "☑️",
    GuessEvaluation.SECRET: "🔍",
    GuessEvaluation.INCORRECT: "✖️",
}
