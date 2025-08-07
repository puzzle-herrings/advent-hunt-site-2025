from collections import defaultdict
import random
from typing import NamedTuple

from django.contrib.auth.decorators import login_required
from django.db.models import F, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.template.response import TemplateResponse
from django.views.decorators.http import require_http_methods, require_safe

from huntsite.puzzles import models as puzzle_models
from huntsite.puzzles import services as puzzle_services
from huntsite.teams import forms, models


@login_required
@require_http_methods(["GET", "POST"])
def account_manage(request):
    """View to manage the account of the user."""
    user = request.user
    initial_data = {"team_name": user.team_name, "members": user.profile.members}
    context = {}

    if request.method == "GET":
        context["form"] = forms.TeamProfileUpdateForm(initial=initial_data)
        return TemplateResponse(request, "account.html", context)

    elif request.method == "POST":
        # Updating team profile
        form = forms.TeamProfileUpdateForm(request.POST, initial=initial_data)
        if form.is_valid():
            if form.has_changed():
                if "team_name" in form.changed_data:
                    user.team_name = form.cleaned_data["team_name"]
                    user.full_clean()
                    user.save()
                if "members" in form.changed_data:
                    user.profile.members = form.cleaned_data["members"]
                    user.profile.full_clean()
                    user.profile.save()
                form.add_success_message()
            else:
                form.add_no_changes_message()
        context["form"] = form

        return render(request, "partials/form.html", context)


@login_required
@require_http_methods(["GET", "POST"])
def account_username_update(request):
    """View to update the username of the user."""
    user = request.user
    context = {}

    if request.method == "GET":
        context["form"] = forms.UsernameUpdateForm(instance=user)
        return TemplateResponse(request, "account_username.html", context)

    elif request.method == "POST":
        form = forms.UsernameUpdateForm(request.POST, instance=user)
        if form.is_valid():
            if form.has_changed():
                form.save()
                form.add_success_message()
            else:
                form.add_no_changes_message()
        context["form"] = form

        return render(request, "partials/form.html", context)


@require_safe
def team_detail(request, pk: int):
    """View to display the team profile of the user."""
    user_manager = (
        models.User.objects
        if request.user.is_tester or request.user.is_staff
        else models.User.nonprivileged
    )
    team = get_object_or_404(user_manager.with_profile().with_flairs(), pk=pk)

    solves = puzzle_services.solve_list_for_user(user=team).select_related("puzzle")
    context = {
        "team": team,
        "solves": solves,
        "is_self": request.user == team,
    }
    return TemplateResponse(request, "team_detail.html", context)


class LeaderboardEntry(NamedTuple):
    team: models.User
    solved_ids: list[int]
    rank: int


@require_safe
def team_list(request):
    """View to display a list of all teams."""

    teams = models.User.nonprivileged.with_flairs().all()
    solves = (
        puzzle_models.Solve.objects.exclude(user__is_tester=True)
        .exclude(is_secret=True)
        .filter(puzzle__puzzle_type__in=puzzle_models.STANDARD_PUZZLE_TYPES)
        .annotate(puzzle_type=F("puzzle__puzzle_type"))
    )
    puzzles = puzzle_models.Puzzle.objects.filter(
        puzzle_type__in=puzzle_models.STANDARD_PUZZLE_TYPES
    )

    solves_by_team = defaultdict(list)
    feeder_solve_count_by_team = defaultdict(int)
    meta_solve_count_by_team = defaultdict(int)
    supermeta_solves_by_team = defaultdict(bool)
    for solve in solves:
        solves_by_team[solve.user_id].append(solve.puzzle_id)
        if solve.puzzle_type == puzzle_models.PuzzleType.FEEDER:
            feeder_solve_count_by_team[solve.user_id] += 1
        elif solve.puzzle_type == puzzle_models.PuzzleType.META:
            meta_solve_count_by_team[solve.user_id] += 1
        elif solve.puzzle_type == puzzle_models.PuzzleType.SUPERMETA:
            supermeta_solves_by_team[solve.user_id] = True
        else:
            # This shouldn't happen, so raise error
            raise ValueError(f"Unexpected puzzle type: {solve.puzzle.title}, {solve.puzzle_type}")

    def _rank_key(team):
        return (
            # Solved supermeta
            not supermeta_solves_by_team[team.id],  # False < True
            # Meta solves
            -meta_solve_count_by_team[team.id],
            # Feeder solves
            -feeder_solve_count_by_team[team.id],
        )

    def _rank_data(teams):
        ranks_map = {}
        rank = 0
        step_size = 1
        rank_keys_by_team = {team.id: _rank_key(team) for team in teams}
        for key in sorted(rank_keys_by_team.values()):
            if key in ranks_map:
                # Is tie, increment step size
                step_size += 1
            else:
                # Next rank
                ranks_map[key] = rank + step_size
                rank += step_size
                # Reset step size
                step_size = 1
        return {team.id: ranks_map[rank_keys_by_team[team.id]] for team in teams}

    ranks = _rank_data(teams)

    leaderboard_data = sorted(
        (
            LeaderboardEntry(
                team=team,
                solved_ids=solves_by_team[team.id],
                rank=ranks[team.id],
            )
            for team in teams
        ),
        key=lambda entry: (
            # First sort by rank
            entry.rank,
            # Then sort randomly, but put self at top
            -1 if entry.team == request.user else random.random(),
        ),
    )

    context = {
        "puzzles": puzzles,
        "leaderboard_data": leaderboard_data,
    }
    return TemplateResponse(request, "team_list.html", context)


@require_safe
def secret_leaderboard(request):
    """View to display the secret leaderboard."""

    has_discovered_secrets = (
        request.user.is_authenticated and request.user.puzzle_state.has_discovered_secrets
    )
    if not has_discovered_secrets and not request.user.is_organizer:
        raise Http404

    teams = models.User.nonprivileged.with_flairs().all()
    solves = (
        puzzle_models.Solve.objects.exclude(user__is_tester=True)
        .filter(
            # Is secret answer solve
            Q(is_secret=True)
            # OR is solve for the secret meta
            | Q(puzzle__puzzle_type=puzzle_models.PuzzleType.SECRET_META)
        )
        .annotate(puzzle_type=F("puzzle__puzzle_type"))
    )
    puzzles = puzzle_models.Puzzle.objects.filter(
        # Has a secret answer
        Q(secret_answer__gt="")
        # OR is the secret meta
        | Q(puzzle_type=puzzle_models.PuzzleType.SECRET_META)
    )

    solves_by_team = defaultdict(list)
    feeder_solve_count_by_team = defaultdict(int)
    secret_meta_solves_by_team = defaultdict(bool)
    supermeta_solves_by_team = defaultdict(bool)
    for solve in solves:
        solves_by_team[solve.user_id].append(solve.puzzle_id)
        if solve.puzzle_type == puzzle_models.PuzzleType.FEEDER:
            feeder_solve_count_by_team[solve.user_id] += 1
        elif solve.puzzle_type == puzzle_models.PuzzleType.SECRET_META:
            secret_meta_solves_by_team[solve.user_id] = True
        elif solve.puzzle_type == puzzle_models.PuzzleType.SUPERMETA:
            supermeta_solves_by_team[solve.user_id] = True
        else:
            # This shouldn't happen, so raise error
            raise ValueError(f"Unexpected puzzle type: {solve.puzzle.title}, {solve.puzzle_type}")

    def _rank_key(team):
        return (
            # Solved supermeta secret
            not supermeta_solves_by_team[team.id],  # False < True
            # Solved secret meta
            not secret_meta_solves_by_team[team.id],  # False < True
            # Feeder secret solves
            -feeder_solve_count_by_team[team.id],
        )

    def _rank_data(teams):
        ranks_map = {}
        rank = 0
        step_size = 1
        rank_keys_by_team = {team.id: _rank_key(team) for team in teams}
        for key in sorted(rank_keys_by_team.values()):
            if key in ranks_map:
                # Is tie, increment step size
                step_size += 1
            else:
                # Next rank
                ranks_map[key] = rank + step_size
                rank += step_size
                # Reset step size
                step_size = 1
        return {team.id: ranks_map[rank_keys_by_team[team.id]] for team in teams}

    ranks = _rank_data(teams)

    leaderboard_data = sorted(
        (
            LeaderboardEntry(
                team=team,
                solved_ids=solves_by_team[team.id],
                rank=ranks[team.id],
            )
            for team in teams
        ),
        key=lambda entry: (
            # First sort by rank
            entry.rank,
            # Then sort randomly, but put self at top
            -1 if entry.team == request.user else random.random(),
        ),
    )

    if not request.user.is_organizer:
        # Only show puzzles that viewer has solved
        puzzles = puzzles.filter(id__in=solves_by_team[request.user.id])

    context = {
        "puzzles": puzzles,
        "leaderboard_data": leaderboard_data,
    }
    return TemplateResponse(request, "secret_leaderboard.html", context)
