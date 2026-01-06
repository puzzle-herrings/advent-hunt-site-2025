from collections import defaultdict
from enum import StrEnum
import random
from typing import Any, Callable, NamedTuple, Sequence

from django.conf import settings
from django.db.models import Max, Prefetch, Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.utils import timezone
from django.views.decorators.http import require_safe
from loguru import logger

from huntsite.content.models import StoryContent
from huntsite.core.enums import HuntState
from huntsite.puzzles import models as puzzle_models
from huntsite.puzzles.services import puzzle_stats_calculate
from huntsite.users.models import PastTester, User
from huntsite.users.utils import is_organizer


@require_safe
def team_detail(request, pk: int):
    """View to display the team profile of the user."""
    context = {}

    if is_organizer(request.user):
        # Organizer can view anybody
        user_queryset = User.objects
    else:
        # Everyone else should only view participants or self
        user_queryset = User.objects.filter_participants_or_user(request.user)

    try:
        team = get_object_or_404(user_queryset.with_profile().with_puzzle_state(), pk=pk)
    except Http404:
        # If hunt state is live, can also view past testers
        if request.hunt_state >= HuntState.LIVE:
            user_queryset = PastTester.objects
            team = get_object_or_404(user_queryset.with_profile().with_puzzle_state(), pk=pk)
        else:
            raise

    is_self = request.user == team

    if team.was_tester:
        testsolves = puzzle_models.Testsolve.objects.filter(user=team).all()
        context["testsolved_puzzle_ids"] = set(testsolves.values_list("puzzle_id", flat=True))
        context["has_tested_supermeta"] = puzzle_models.Testsolve.objects.filter(
            user=team, puzzle__puzzle_type=puzzle_models.PuzzleType.SUPERMETA
        ).exists()
        puzzle_count = puzzle_models.Puzzle.objects.all().count()
        context["tested_all_puzzles"] = testsolves.count() >= puzzle_count

    context |= {
        "team": team,
        "is_self": is_self,
    }

    solves = puzzle_models.Solve.objects.filter(user=team).prefetch_related(
        Prefetch(
            "puzzle",
            queryset=puzzle_models.Puzzle.objects.with_visibility_for(
                request.user, as_of=request.effective_now
            ),
        )
    )

    ## Check if secrets need to be filtered
    # Viewing self, include all
    if request.user == team:
        pass
    # Post-hunt, include all
    elif request.hunt_state >= HuntState.ENDED:
        pass
    # If anonymous or user hasn't discovered secrets, exclude secret solves
    elif not request.user.is_authenticated or not request.user.puzzle_state.has_discovered_secrets:
        solves = solves.exclude(is_secret=True).exclude(
            puzzle__puzzle_type=puzzle_models.PuzzleType.SECRET_META
        )
    # Viewing another user who has discovered secrets
    else:
        # Check for which secret answers current user has discovered and filter to matching ones
        self_secret_solves = (
            puzzle_models.Solve.objects.filter(user=request.user)
            .filter(
                Q(is_secret=True) | Q(puzzle__puzzle_type=puzzle_models.PuzzleType.SECRET_META)
            )
            .values_list("puzzle_id", flat=True)
        )
        solves = solves.filter(
            (Q(is_secret=False) & ~Q(puzzle__puzzle_type=puzzle_models.PuzzleType.SECRET_META))
            | Q(puzzle_id__in=self_secret_solves)
        )

    ## Check if solves need to be filtered for a past tester
    if team.was_tester and not is_self and request.hunt_state <= HuntState.LIVE:
        should_hide = testsolves.filter(hide_solve=True).values_list("puzzle_id", flat=True)
        solves = solves.exclude(puzzle_id__in=should_hide)

    context["solves"] = solves.order_by("-created_at")
    return TemplateResponse(request, "team_detail.html", context)


class RankEntry(NamedTuple):
    key: tuple
    rank: int | None


class LeaderboardEntry(NamedTuple):
    team: User
    solved_ids: set[int]
    key: Any
    rank: int | None
    feeder_solve_count: int = 0
    meta_solve_count: int = 0


def _calculate_ranks(
    teams: Sequence[User], key_fn: Callable, exclude_id: int | None = None
) -> dict[int, RankEntry]:
    ranks_map = {}  # dict of key -> rank
    rank = 0
    step_size = 1
    rank_keys_by_team = {team.id: key_fn(team) for team in teams}  # dict of team_id -> key
    for team_id, key in sorted(rank_keys_by_team.items(), key=lambda item: item[1]):
        if exclude_id is not None and team_id == exclude_id:
            continue
        if key in ranks_map:
            # Is tie, increment step size
            step_size += 1
        else:
            # Next rank
            ranks_map[key] = rank + step_size
            rank += step_size
            # Reset step size
            step_size = 1
    return {
        team_id: RankEntry(key, ranks_map.get(key)) for team_id, key in rank_keys_by_team.items()
    }


class PastTesterLeaderboardEntry(NamedTuple):
    team: PastTester
    solved_ids: set[int]
    testsolved_ids: set[int]
    meta_solve_count: int
    tested_meta_count: int
    tested_supermeta: bool


@require_safe
def team_list(request):
    """View to display a list of all teams."""

    if request.hunt_state < HuntState.ENDED:
        teams = User.objects.filter_participants_or_user(request.user).with_puzzle_state().all()

        teams_count = teams.count()
        if request.user.is_authenticated and not request.user.is_participant:
            teams_count -= 1  # Exclude self from count if not participant

        # Users to include in solve query
        include_users = Q(user__is_participant=True)  # Is a participant
        if request.user.is_authenticated:
            include_users |= Q(user=request.user)  # or is current user
    else:
        # Don't need logic for including self if not a participant
        teams = User.objects.filter_participants().with_puzzle_state().all()
        teams_count = teams.count()
        # Users to include in solve query
        include_users = Q(user__is_participant=True)  # Is a participant

    solve_rows = (
        puzzle_models.Solve.objects.filter(include_users)
        # Exclude secret solves
        .exclude(is_secret=True)
        # Exclude non-standard puzzles
        .filter(puzzle__puzzle_type__in=puzzle_models.STANDARD_PUZZLE_TYPES)
        .values_list("user_id", "puzzle_id", "puzzle__puzzle_type")
    )
    puzzles = puzzle_models.Puzzle.objects.filter(
        puzzle_type__in=puzzle_models.STANDARD_PUZZLE_TYPES
    )

    feeders = []
    metas = []
    supermeta = None
    for puzzle in puzzles:
        if puzzle.puzzle_type == puzzle_models.PuzzleType.FEEDER:
            feeders.append(puzzle)
        elif puzzle.puzzle_type == puzzle_models.PuzzleType.META:
            metas.append(puzzle)
        elif puzzle.puzzle_type == puzzle_models.PuzzleType.SUPERMETA:
            supermeta = puzzle

    ## Calculate leaderboard ranking

    # Collect solve data
    solves_by_team = defaultdict(list)
    feeder_solve_count_by_team = defaultdict(int)
    meta_solve_count_by_team = defaultdict(int)
    supermeta_solves_by_team = defaultdict(bool)
    for user_id, puzzle_id, puzzle_type in solve_rows:
        solves_by_team[user_id].append(puzzle_id)
        if puzzle_type == puzzle_models.PuzzleType.FEEDER:
            feeder_solve_count_by_team[user_id] += 1
        elif puzzle_type == puzzle_models.PuzzleType.META:
            meta_solve_count_by_team[user_id] += 1
        elif puzzle_type == puzzle_models.PuzzleType.SUPERMETA:
            supermeta_solves_by_team[user_id] = True
        else:
            raise ValueError(f"Unexpected puzzle type {puzzle_type} for puzzle ID {puzzle_id}")

    def _rank_key(team):
        return (
            # Solved supermeta
            not supermeta_solves_by_team[team.id],  # False < True
            # Meta solves
            -meta_solve_count_by_team[team.id],
            # Feeder solves
            -feeder_solve_count_by_team[team.id],
        )

    ranks_data = _calculate_ranks(
        teams,
        _rank_key,
        exclude_id=request.user.id
        if (request.user.is_authenticated and not request.user.is_participant)
        else None,
    )

    def _sort_key(entry: LeaderboardEntry):
        if request.hunt_state < HuntState.ENDED:
            return (
                # First sort by rank key
                entry.key,
                # Then sort randomly, but put self at top
                -1 if entry.team == request.user else random.random(),
            )
        else:
            return (
                # First sort by rank key
                entry.key,
                # Then stably sort by team ID. We'll randomize ties clientside.
                entry.team.id,
            )

    leaderboard_data = sorted(
        (
            LeaderboardEntry(
                team=team,
                solved_ids=set(solves_by_team[team.id]),
                key=ranks_data[team.id].key,
                rank=ranks_data[team.id].rank,
                feeder_solve_count=feeder_solve_count_by_team[team.id],
                meta_solve_count=meta_solve_count_by_team[team.id],
            )
            for team in teams
        ),
        key=_sort_key,
    )

    ## Past Tester leaderboard
    past_testers = PastTester.objects.with_puzzle_state().all()
    past_tester_solve_rows = (
        puzzle_models.Solve.objects.filter(user__was_tester=True)
        # Exclude secret solves
        .exclude(is_secret=True)
        # Exclude non-standard puzzles
        .filter(puzzle__puzzle_type__in=puzzle_models.STANDARD_PUZZLE_TYPES)
        .values_list("user_id", "puzzle_id", "puzzle__puzzle_type")
    )
    past_tester_testsolve_rows = puzzle_models.Testsolve.objects.values_list(
        "user_id", "puzzle_id", "puzzle__puzzle_type"
    )
    past_tester_solves_by_team = defaultdict(list)
    past_tester_meta_solve_count_by_team = defaultdict(int)
    for user_id, puzzle_id, puzzle_type in past_tester_solve_rows:
        past_tester_solves_by_team[user_id].append(puzzle_id)
        if puzzle_type == puzzle_models.PuzzleType.META:
            past_tester_meta_solve_count_by_team[user_id] += 1
    past_tester_testsolves_by_team = defaultdict(list)
    past_tester_tested_meta_count_by_team = defaultdict(int)
    past_tester_tested_supermeta_by_team = defaultdict(bool)
    for user_id, puzzle_id, puzzle_type in past_tester_testsolve_rows:
        past_tester_testsolves_by_team[user_id].append(puzzle_id)
        if puzzle_type == puzzle_models.PuzzleType.META:
            past_tester_tested_meta_count_by_team[user_id] += 1
        if puzzle_type == puzzle_models.PuzzleType.SUPERMETA:
            past_tester_tested_supermeta_by_team[user_id] = True
    past_tester_leaderboard_data = sorted(
        (
            PastTesterLeaderboardEntry(
                team=team,
                solved_ids=set(past_tester_solves_by_team[team.id]),
                meta_solve_count=past_tester_meta_solve_count_by_team[team.id],
                testsolved_ids=set(past_tester_testsolves_by_team[team.id]),
                tested_meta_count=past_tester_tested_meta_count_by_team[team.id],
                tested_supermeta=past_tester_tested_supermeta_by_team[team.id],
            )
            for team in past_testers
        ),
        key=lambda entry: entry.team.team_name,
    )

    context = {
        "teams_count": teams_count,
        "feeders": feeders,
        "metas": metas,
        "supermeta": supermeta,
        "leaderboard_data": leaderboard_data,
        "past_tester_leaderboard_data": past_tester_leaderboard_data,
    }

    return TemplateResponse(request, "team_list.html", context)


class PuzzleEntryVisibility(StrEnum):
    HIDDEN = "hidden"  # Future unsolved secret feeder or locked secret meta/supermeta (hide)
    HINTED = "hinted"  # Prior unsolved secret feeder
    UNKNOWN = "unknown"  # Shown if at least one future secret feeder exists
    VISIBLE = "visible"

    @property
    def do_not_call_in_templates(self):
        """Turn off calling in templates, otherwise value access doesn't work properly.
        https://stackoverflow.com/questions/35953132/how-to-access-enum-types-in-django-templates
        """
        return True


class SecretLeaderboardEntry(NamedTuple):
    team: User
    solved_ids: set[int]
    key: Any
    rank: int | None


class PastTesterSecretLeaderboardEntry(NamedTuple):
    team: PastTester
    solved_ids: set[int]
    testsolved_ids: set[int]
    tested_supermeta: bool


@require_safe
def secret_content(request):
    if request.hunt_state < HuntState.ENDED:
        return _secret_content(request)
    else:
        return _secret_content_post_hunt(request)


@require_safe
def _secret_content(request):
    """View to display the secret content page."""

    has_discovered_secrets = (
        request.user.is_authenticated and request.user.puzzle_state.has_discovered_secrets
    )
    if not has_discovered_secrets and not is_organizer(request.user):
        raise Http404

    ## Should reveal ranks?
    final_feeder_available_at = puzzle_models.Puzzle.objects.filter(
        puzzle_type=puzzle_models.PuzzleType.FEEDER
    ).aggregate(Max("available_at"))["available_at__max"]
    should_reveal_ranks = (
        request.hunt_state >= HuntState.ENDED  # hunt ended
        or (
            request.user.puzzle_state.has_supermeta_secret_solved  # solved supermeta secret
            and (
                request.user.puzzle_state.secret_solve_count >= 7  # solved all secret feeders
                or (
                    final_feeder_available_at
                    and request.effective_now
                    >= final_feeder_available_at + timezone.timedelta(days=1)
                )  # 1 day after final feeder
            )
        )
    )

    ## Query data

    # Users to include in solve query
    include_users = Q(user__is_participant=True)  # Is a participant
    if request.user.is_authenticated:
        include_users |= Q(user=request.user)  # or is current user

    solves = puzzle_models.Solve.objects.filter(include_users).filter(
        # Is secret answer solve
        Q(is_secret=True)
        # OR is solve for the secret meta
        | Q(puzzle__puzzle_type=puzzle_models.PuzzleType.SECRET_META)
    )
    solve_rows = solves.values_list("user_id", "puzzle_id", "puzzle__puzzle_type")

    # Get teams
    teams = (
        User.objects.filter_participants_or_user(request.user)
        .with_puzzle_state()
        .filter(solves__in=solves)
        .distinct()
    )

    # Get puzzles
    feeder_puzzles = puzzle_models.Puzzle.objects.filter(
        puzzle_type=puzzle_models.PuzzleType.FEEDER,
        secret_answer__gt="",
    )
    secret_meta_puzzle = puzzle_models.Puzzle.objects.filter(
        puzzle_type=puzzle_models.PuzzleType.SECRET_META
    ).first()
    supermeta_puzzle = puzzle_models.Puzzle.objects.filter(
        puzzle_type=puzzle_models.PuzzleType.SUPERMETA
    ).first()
    puzzles = list(feeder_puzzles) + [secret_meta_puzzle, supermeta_puzzle]

    ## Calculate leaderboard ranking

    # Collect solve data
    solves_by_team = defaultdict(list)
    feeder_solve_count_by_team = defaultdict(int)
    secret_meta_solves_by_team = defaultdict(bool)
    supermeta_solves_by_team = defaultdict(bool)
    for user_id, puzzle_id, puzzle_type in solve_rows:
        solves_by_team[user_id].append(puzzle_id)
        if puzzle_type == puzzle_models.PuzzleType.FEEDER:
            feeder_solve_count_by_team[user_id] += 1
        elif puzzle_type == puzzle_models.PuzzleType.SECRET_META:
            secret_meta_solves_by_team[user_id] = True
        elif puzzle_type == puzzle_models.PuzzleType.SUPERMETA:
            supermeta_solves_by_team[user_id] = True
        else:
            raise ValueError(f"Unexpected puzzle type {puzzle_type} for puzzle ID {puzzle_id}")

    def _rank_key(team):
        if should_reveal_ranks:
            return (
                # Solved supermeta secret
                not supermeta_solves_by_team[team.id],  # False < True
                # Solved secret meta
                not secret_meta_solves_by_team[team.id],  # False < True
                # Feeder secret solves
                -feeder_solve_count_by_team[team.id],
            )
        else:
            return -1  # All tied

    ranks_data = _calculate_ranks(
        teams,
        _rank_key,
        exclude_id=request.user.id
        if (request.user.is_authenticated and not request.user.is_participant)
        else None,
    )

    leaderboard_data_dict = dict(
        sorted(
            (
                (
                    team.id,
                    SecretLeaderboardEntry(
                        team=team,
                        solved_ids=set(solves_by_team[team.id]),
                        key=ranks_data[team.id].key,
                        rank=ranks_data[team.id].rank,
                    ),
                )
                for team in teams
            ),
            key=lambda entry_tuple: (
                # First sort by key
                entry_tuple[1].key,
                # Then sort randomly, but put self at top
                -1 if entry_tuple[1].team == request.user else random.random(),
            ),
        )
    )

    ## PUZZLE ENTRY VISIBILITY LOGIC ##
    # Figure out which puzzles are visible/hinted/hidden for the current user based on their solves
    feeder_entry_visibility = [
        PuzzleEntryVisibility.VISIBLE
        if puzzle.id in solves_by_team[request.user.id]
        else PuzzleEntryVisibility.HIDDEN
        for puzzle in feeder_puzzles
    ]
    last_solve = -1
    # Find the last solve
    # Iterate through feeder entries backwards
    for i in range(len(feeder_entry_visibility) - 1, -1, -1):
        if feeder_entry_visibility[i] == PuzzleEntryVisibility.VISIBLE:
            last_solve = i
            break
    # Mark all prior unsolved as hinted
    for i in range(last_solve):
        if feeder_entry_visibility[i] == PuzzleEntryVisibility.HIDDEN:
            feeder_entry_visibility[i] = PuzzleEntryVisibility.HINTED
    # Mark the next unsolved as unknown
    if last_solve + 1 < len(feeder_entry_visibility):
        feeder_entry_visibility[last_solve + 1] = PuzzleEntryVisibility.UNKNOWN

    puzzle_entry_visibility = {
        feeder.id: vis for feeder, vis in zip(feeder_puzzles, feeder_entry_visibility)
    }

    # Secret meta visibility
    # Should be visible if secret meta is unlocked
    puzzle_entry_visibility[secret_meta_puzzle.id] = (
        PuzzleEntryVisibility.VISIBLE
        if request.user.puzzle_state.has_secret_meta_unlocked
        else PuzzleEntryVisibility.HIDDEN
    )

    # Supermeta visibility
    # Should be visible if the user has solved the supermeta's secret answer
    puzzle_entry_visibility[supermeta_puzzle.id] = (
        PuzzleEntryVisibility.VISIBLE
        if supermeta_solves_by_team[request.user.id]
        else PuzzleEntryVisibility.HIDDEN
    )

    ## Story content ##
    story_content = StoryContent.get_solo()

    ## Past Tester leaderboard
    past_tester_solves = puzzle_models.Solve.objects.filter(user__was_tester=True).filter(
        # Is secret answer solve
        Q(is_secret=True)
        # OR is solve for the secret meta
        | Q(puzzle__puzzle_type=puzzle_models.PuzzleType.SECRET_META)
    )
    past_tester_solve_rows = past_tester_solves.values_list(
        "user_id", "puzzle_id", "puzzle__puzzle_type"
    )
    past_testers = (
        PastTester.objects.filter(solves__in=past_tester_solves).distinct().with_puzzle_state()
    )
    past_tester_testsolve_rows = puzzle_models.Testsolve.objects.values_list(
        "user_id", "puzzle_id", "puzzle__puzzle_type"
    )
    # Collect solve data
    past_tester_solves_by_team = defaultdict(list)
    for user_id, puzzle_id, _ in past_tester_solve_rows:
        past_tester_solves_by_team[user_id].append(puzzle_id)
    past_tester_testsolves_by_team = defaultdict(list)
    past_tester_tested_supermeta_by_team = defaultdict(bool)
    for user_id, puzzle_id, puzzle_type in past_tester_testsolve_rows:
        past_tester_testsolves_by_team[user_id].append(puzzle_id)
        if puzzle_type == puzzle_models.PuzzleType.SUPERMETA:
            past_tester_tested_supermeta_by_team[user_id] = True
    past_tester_leaderboard_data_dict = dict(
        sorted(
            (
                (
                    team.id,
                    PastTesterSecretLeaderboardEntry(
                        team=team,
                        solved_ids=set(past_tester_solves_by_team[team.id]),
                        testsolved_ids=set(past_tester_testsolves_by_team[team.id]),
                        tested_supermeta=past_tester_tested_supermeta_by_team[team.id],
                    ),
                )
                for team in past_testers
            ),
            key=lambda entry_tuple: entry_tuple[1].team.team_name,
        )
    )

    ## Go through solves and exclude teams that have only solved hidden secrets
    for team in teams:
        has_any_non_hidden_solves = False
        for puzzle_id in solves_by_team[team.id]:
            if puzzle_entry_visibility.get(puzzle_id) in (
                PuzzleEntryVisibility.VISIBLE,
                PuzzleEntryVisibility.HINTED,
            ):
                has_any_non_hidden_solves = True
                break
        if not has_any_non_hidden_solves:
            # Remove from leaderboard
            try:
                leaderboard_data_dict.pop(team.id)
            except KeyError:
                logger.exception(
                    f"Team {team.team_name} ({team.id}) not found in leaderboard_data_dict "
                    "while filtering for non-hidden secret solves.",
                    event="secret_leaderboard_filtering_error",
                )
    for team in past_testers:
        has_any_non_hidden_solves = False
        for puzzle_id in past_tester_solves_by_team[team.id]:
            if puzzle_entry_visibility.get(puzzle_id) in (
                PuzzleEntryVisibility.VISIBLE,
                PuzzleEntryVisibility.HINTED,
            ):
                has_any_non_hidden_solves = True
                break
        if not has_any_non_hidden_solves:
            # Remove from past tester leaderboard
            try:
                past_tester_leaderboard_data_dict.pop(team.id)
            except KeyError:
                logger.exception(
                    f"Team {team.team_name} ({team.id}) not found in "
                    "past_tester_leaderboard_data_dict while filtering for "
                    "non-hidden secret solves.",
                    event="secret_leaderboard_filtering_error",
                )

    context = {
        "story_content": story_content,
        "puzzles": puzzles,
        "puzzle_entry_visibility": puzzle_entry_visibility,
        "PuzzleEntryVisibility": PuzzleEntryVisibility,
        "secret_meta_puzzle": secret_meta_puzzle,
        "should_reveal_ranks": should_reveal_ranks,
        "leaderboard_data_dict": leaderboard_data_dict,
        "past_tester_leaderboard_data_dict": past_tester_leaderboard_data_dict,
        "user_solves": set(solves_by_team.get(request.user.id, [])),
        "has_solved_supermeta_secret": supermeta_solves_by_team.get(request.user.id, False),
    }

    # Secret Discord server link
    if request.user.puzzle_state.has_secret_meta_unlocked and settings.DISCORD_SECRET_SERVER_LINK:
        context["DISCORD_SECRET_SERVER_LINK"] = settings.DISCORD_SECRET_SERVER_LINK

    return TemplateResponse(request, "secret_content.html", context)


def _secret_content_post_hunt(request):
    ## Query data

    # Users to include in solve query
    include_users = Q(user__is_participant=True)  # Is a participant

    solves = puzzle_models.Solve.objects.filter(include_users).filter(
        # Is secret answer solve
        Q(is_secret=True)
        # OR is solve for the secret meta
        | Q(puzzle__puzzle_type=puzzle_models.PuzzleType.SECRET_META)
    )
    solve_rows = solves.values_list("user_id", "puzzle_id", "puzzle__puzzle_type")

    # Get teams
    teams = (
        User.objects.filter_participants()
        .with_puzzle_state()
        .filter(solves__in=solves)
        .distinct()
        .order_by("id")
    )

    # Get puzzles
    feeder_puzzles = puzzle_models.Puzzle.objects.filter(
        puzzle_type=puzzle_models.PuzzleType.FEEDER,
        secret_answer__gt="",
    )
    secret_meta_puzzle = puzzle_models.Puzzle.objects.filter(
        puzzle_type=puzzle_models.PuzzleType.SECRET_META
    ).first()
    supermeta_puzzle = puzzle_models.Puzzle.objects.filter(
        puzzle_type=puzzle_models.PuzzleType.SUPERMETA
    ).first()
    puzzles = list(feeder_puzzles) + [secret_meta_puzzle, supermeta_puzzle]

    # Get puzzle stats
    puzzle_stats_by_id = puzzle_stats_calculate(puzzles)

    ## Calculate leaderboard ranking

    # Collect solve data
    solves_by_team = defaultdict(list)
    feeder_solve_count_by_team = defaultdict(int)
    secret_meta_solves_by_team = defaultdict(bool)
    supermeta_solves_by_team = defaultdict(bool)
    for user_id, puzzle_id, puzzle_type in solve_rows:
        solves_by_team[user_id].append(puzzle_id)
        if puzzle_type == puzzle_models.PuzzleType.FEEDER:
            feeder_solve_count_by_team[user_id] += 1
        elif puzzle_type == puzzle_models.PuzzleType.SECRET_META:
            secret_meta_solves_by_team[user_id] = True
        elif puzzle_type == puzzle_models.PuzzleType.SUPERMETA:
            supermeta_solves_by_team[user_id] = True
        else:
            raise ValueError(f"Unexpected puzzle type {puzzle_type} for puzzle ID {puzzle_id}")

    def _rank_key(team):
        # Convert all to int for sorting in JavaScript
        return (
            # Solved supermeta secret
            int(not supermeta_solves_by_team[team.id]),  # False < True
            # Solved secret meta
            int(not secret_meta_solves_by_team[team.id]),  # False < True
            # Feeder secret solves
            -feeder_solve_count_by_team[team.id],
        )

    ranks_data = _calculate_ranks(
        teams,
        _rank_key,
        exclude_id=request.user.id
        if (request.user.is_authenticated and not request.user.is_participant)
        else None,
    )

    leaderboard_data_dict = {
        team.id: SecretLeaderboardEntry(
            team=team,
            solved_ids=set(solves_by_team[team.id]),
            key=ranks_data[team.id].key,
            rank=ranks_data[team.id].rank,
        )
        for team in teams
    }

    ## Story content ##
    story_content = StoryContent.get_solo()

    ## Past Tester leaderboard
    past_tester_solves = puzzle_models.Solve.objects.filter(user__was_tester=True).filter(
        # Is secret answer solve
        Q(is_secret=True)
        # OR is solve for the secret meta
        | Q(puzzle__puzzle_type=puzzle_models.PuzzleType.SECRET_META)
    )
    past_tester_solve_rows = past_tester_solves.values_list(
        "user_id", "puzzle_id", "puzzle__puzzle_type"
    )
    past_testers = (
        PastTester.objects.filter(solves__in=past_tester_solves).distinct().with_puzzle_state()
    )
    past_tester_testsolve_rows = puzzle_models.Testsolve.objects.values_list(
        "user_id", "puzzle_id", "puzzle__puzzle_type"
    )
    # Collect solve data
    past_tester_solves_by_team = defaultdict(list)
    for user_id, puzzle_id, _ in past_tester_solve_rows:
        past_tester_solves_by_team[user_id].append(puzzle_id)
    past_tester_testsolves_by_team = defaultdict(list)
    past_tester_tested_supermeta_by_team = defaultdict(bool)
    for user_id, puzzle_id, puzzle_type in past_tester_testsolve_rows:
        past_tester_testsolves_by_team[user_id].append(puzzle_id)
        if puzzle_type == puzzle_models.PuzzleType.SUPERMETA:
            past_tester_tested_supermeta_by_team[user_id] = True
    past_tester_leaderboard_data_dict = dict(
        sorted(
            (
                (
                    team.id,
                    PastTesterSecretLeaderboardEntry(
                        team=team,
                        solved_ids=set(past_tester_solves_by_team[team.id]),
                        testsolved_ids=set(past_tester_testsolves_by_team[team.id]),
                        tested_supermeta=past_tester_tested_supermeta_by_team[team.id],
                    ),
                )
                for team in past_testers
            ),
            key=lambda entry_tuple: entry_tuple[1].team.team_name,
        )
    )

    context = {
        "story_content": story_content,
        "puzzles": puzzles,
        "secret_meta_puzzle": secret_meta_puzzle,
        "puzzle_stats_by_id": puzzle_stats_by_id,
        "leaderboard_data_dict": leaderboard_data_dict,
        "past_tester_leaderboard_data_dict": past_tester_leaderboard_data_dict,
    }
    return TemplateResponse(request, "secret_content_post_hunt.html", context)


@require_safe
def clientside_controls(request):
    """View to manage all clientside answer checker data."""
    if request.hunt_state < HuntState.ENDED:
        raise Http404
    puzzles = puzzle_models.Puzzle.objects.all()
    context = {
        "puzzles": puzzles,
    }
    return TemplateResponse(request, "clientside_controls.html", context)
