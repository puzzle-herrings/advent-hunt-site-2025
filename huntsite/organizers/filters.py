from django import forms
import django_filters

from huntsite.puzzles.models import Guess, GuessEvaluation, Puzzle, Solve
from huntsite.puzzles.utils import normalize_answer

EVALUATION_LABELS = {
    GuessEvaluation.CORRECT: "✅ Correct",
    GuessEvaluation.INTERMEDIATE: "☑️ Intermediate",
    GuessEvaluation.SECRET: "🔍 Secret",
    GuessEvaluation.INCORRECT: "✖️ Incorrect",
}


class OrganizerSolveFilter(django_filters.FilterSet):
    """Filter set for the organizer solves table."""

    SOLVE_TYPE_STRAIGHT = "straight"
    SOLVE_TYPE_SECRET = "secret"
    PARTICIPANT = "participant"
    NONPARTICIPANT = "nonparticipant"

    team = django_filters.CharFilter(
        label="Team name",
        field_name="user__team_name",
        lookup_expr="icontains",
        widget=forms.TextInput(attrs={"class": "input", "placeholder": "Contains..."}),
    )
    puzzle = django_filters.ModelChoiceFilter(
        label="Puzzle",
        field_name="puzzle",
        queryset=Puzzle.objects.order_by("order_by", "title"),
        empty_label="All puzzles",
        widget=forms.Select(),
    )
    solve_type = django_filters.ChoiceFilter(
        label="Solve type",
        choices=(
            (SOLVE_TYPE_STRAIGHT, "✅ Straight"),
            (SOLVE_TYPE_SECRET, "🔍 Secret"),
        ),
        empty_label="All solve types",
        method="filter_solve_type",
        widget=forms.Select(),
    )
    participant_type = django_filters.ChoiceFilter(
        label="Team type",
        choices=(
            (PARTICIPANT, "Participant"),
            (NONPARTICIPANT, "Nonparticipant"),
        ),
        method="filter_participant_type",
        initial=PARTICIPANT,
        widget=forms.Select(),
    )

    class Meta:
        model = Solve
        fields = ["team", "puzzle", "solve_type"]

    def filter_solve_type(self, queryset, name, value):
        if value == self.SOLVE_TYPE_SECRET:
            return queryset.filter(is_secret=True)
        if value == self.SOLVE_TYPE_STRAIGHT:
            return queryset.filter(is_secret=False)
        return queryset

    def filter_participant_type(self, queryset, name, value):
        if value == self.PARTICIPANT:
            return queryset.filter(user__is_participant=True)
        if value == self.NONPARTICIPANT:
            return queryset.filter(user__is_participant=False)
        return queryset


class OrganizerGuessFilter(django_filters.FilterSet):
    """Filter set for the organizer guesses table."""

    PARTICIPANT = "participant"
    NONPARTICIPANT = "nonparticipant"

    team = django_filters.CharFilter(
        label="Team name",
        field_name="user__team_name",
        lookup_expr="icontains",
        widget=forms.TextInput(attrs={"class": "input", "placeholder": "Contains..."}),
    )
    puzzle = django_filters.ModelChoiceFilter(
        label="Puzzle",
        field_name="puzzle",
        queryset=Puzzle.objects.order_by("order_by", "title"),
        empty_label="All puzzles",
        widget=forms.Select(),
    )
    guess_text = django_filters.CharFilter(
        label="Guess text",
        method="filter_guess_text",
        widget=forms.TextInput(attrs={"class": "input", "placeholder": "Contains..."}),
    )
    evaluation = django_filters.ChoiceFilter(
        label="Evaluation",
        field_name="evaluation",
        choices=[(value, EVALUATION_LABELS[value]) for value, _ in GuessEvaluation.choices],
        empty_label="All results",
        widget=forms.Select(),
    )
    participant_type = django_filters.ChoiceFilter(
        label="Team type",
        choices=(
            (PARTICIPANT, "Participant"),
            (NONPARTICIPANT, "Nonparticipant"),
        ),
        method="filter_participant_type",
        initial=PARTICIPANT,
        widget=forms.Select(),
    )

    class Meta:
        model = Guess
        fields = ["team", "puzzle", "guess_text", "evaluation"]

    def filter_participant_type(self, queryset, name, value):
        if value == self.PARTICIPANT:
            return queryset.filter(user__is_participant=True)
        if value == self.NONPARTICIPANT:
            return queryset.filter(user__is_participant=False)
        return queryset

    def filter_guess_text(self, queryset, name, value):
        if not value:
            return queryset
        normalized = normalize_answer(value)
        return queryset.filter(text_normalized__contains=normalized)
