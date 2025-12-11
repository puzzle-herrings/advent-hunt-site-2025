from dataclasses import dataclass
from typing import Iterable

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone
from loguru import logger

from huntsite.organizers.services import post_message_to_discord_on_commit
from huntsite.organizers.utils import (
    should_notify_guesses,
    should_notify_secret_meta_guesses,
    should_notify_solves,
    should_notify_unlocks,
)
from huntsite.puzzles.models import (
    Guess,
    GuessEvaluation,
    Puzzle,
    PuzzleStats,
    PuzzleType,
    Solve,
    TeamStats,
    UserPuzzleState,
)
from huntsite.puzzles.utils import normalize_answer
from huntsite.users.models import User
from huntsite.users.utils import is_supertester, is_tester

ALREADY_SUBMITTED = object()
"""Sentinel object to indicate that a guess has already been submitted."""

NOT_READY = object()
"""Sentinel object to indicate that a user is not ready to submit this guess."""

RATE_LIMIT_EXCEEDED = object()
"""Sentinel object to indicate that a guess rate limit has been exceeded."""

EMPTY = object()
"""Sentinel object to indicate that a guess is an empty string."""

NORMALIZED_IS_EMPTY = object()
"""Sentinel object to indicate that a normalized guess is an empty string."""


def guess_list_for_puzzle_and_user(puzzle: Puzzle, user: User) -> Iterable[Guess]:
    """Function to return all guesses for a puzzle by a team."""
    return Guess.objects.filter(puzzle=puzzle, user=user)


GUESS_RESPONSE_DEFAULT_MESSAGES = {
    GuessEvaluation.CORRECT: "Correct! 🎉",
    GuessEvaluation.INCORRECT: "Incorrect.",
    GuessEvaluation.INTERMEDIATE: "You got an intermediate answer!",
    GuessEvaluation.SECRET: "You found a secret answer!",
    ALREADY_SUBMITTED: "You've already submitted that guess.",
    RATE_LIMIT_EXCEEDED: (
        '<i class="bi bi-sign-stop-fill"></i> '
        "You have exceeded your guess limit. Please wait before submitting more guesses."
    ),
    NOT_READY: (
        '<i class="bi bi-sign-stop-fill"></i> '
        "You are not yet ready to use this negotiation tactic. "
        "Go on a side quest first, and then try it again later."
    ),
    EMPTY: "Guesses should not be empty.",
    NORMALIZED_IS_EMPTY: (
        "Guesses should be alphabetic characters. "
        "Non-alphabetic characters (numbers, punctuation) are ignored."
    ),
}

GUESS_EVALUATION_EMOJI = {
    GuessEvaluation.CORRECT: "✅",
    GuessEvaluation.INCORRECT: "❌",
    GuessEvaluation.INTERMEDIATE: "☑️",
    GuessEvaluation.SECRET: "🔍",
}


@dataclass
class GuessResult:
    evaluation: GuessEvaluation | object
    message: str
    guesses_available_count: int
    discovered_secret: bool = False
    unlocked_secret_meta: bool = False
    unlocked_supermeta: bool = False
    solved_supermeta: bool = False
    solved_supermeta_secret: bool = False


SECRET_META_UNLOCK_SOLVE_COUNT = 3
SUPERMETA_UNLOCK_META_SOLVE_COUNT = 4


def guess_get_available_count(puzzle: Puzzle, user: User) -> int:
    """Check how many guesses are available for a user on a puzzle against the rate limit."""
    # Correct, Intermediate, and Secret guesses are not rate-limited
    # Only Incorrect guesses count against the rate limit
    in_window_guess_count = Guess.objects.filter(
        puzzle=puzzle,
        user=user,
        evaluation=GuessEvaluation.INCORRECT,
        created_at__gte=timezone.now() - timezone.timedelta(hours=puzzle.guess_limit_hours),
    ).count()

    return puzzle.guess_limit_count - in_window_guess_count


@transaction.atomic
def guess_submit(puzzle: Puzzle, user: User, guess_text: str) -> GuessResult:
    """Function to handle the submission of a guess to a puzzle."""
    with logger.contextualize(
        puzzle=puzzle.title,
        puzzle_key=puzzle.natural_key,
        puzzle_type=puzzle.puzzle_type,
        guess=guess_text,
    ):
        logger.info(
            f"Team '{user.team_name}' ({user.username}) "
            f"submitted guess for puzzle {puzzle}: {guess_text}",
            event="guess_submit",
        )

        # Check rate limit
        guesses_available_count = guess_get_available_count(puzzle, user)
        if guesses_available_count <= 0 and not is_supertester(user):
            logger.info(
                "Team has exceeded their guess rate limit.",
                event="guess_rate_limit_exceeded",
                limit_count=puzzle.guess_limit_count,
                limit_hours=puzzle.guess_limit_hours,
            )
            return GuessResult(
                evaluation=RATE_LIMIT_EXCEEDED,
                message=GUESS_RESPONSE_DEFAULT_MESSAGES[RATE_LIMIT_EXCEEDED],
                guesses_available_count=guesses_available_count,
            )

        # Empty guess check
        if not guess_text.strip():
            logger.info("Guess is an empty string.", event="guess_is_empty")
            return GuessResult(
                evaluation=EMPTY,
                message=GUESS_RESPONSE_DEFAULT_MESSAGES[EMPTY],
                guesses_available_count=guesses_available_count,
            )

        guess_text_normalized = normalize_answer(guess_text)

        # All non-alpha guess check
        if not guess_text_normalized:
            logger.info(
                "Normalized guess is an empty string.",
                event="guess_normalized_is_empty",
            )
            return GuessResult(
                evaluation=NORMALIZED_IS_EMPTY,
                message=GUESS_RESPONSE_DEFAULT_MESSAGES[NORMALIZED_IS_EMPTY],
                guesses_available_count=guesses_available_count,
            )

        # Check if guess already exists
        if Guess.objects.filter(
            user=user, puzzle=puzzle, text_normalized=guess_text_normalized
        ).exists():
            logger.info("Guess was 'already_submitted'.", event="guess_already_submitted")
            return GuessResult(
                evaluation=ALREADY_SUBMITTED,
                message=GUESS_RESPONSE_DEFAULT_MESSAGES[ALREADY_SUBMITTED],
                guesses_available_count=guesses_available_count,
            )

        # If supermeta, check if this is secret answer but user hasn't solved secret meta yet
        # Short-circuit in that case and reject
        if puzzle.is_supermeta and puzzle.secret_answer:
            state = user.puzzle_state
            if (
                not state.has_secret_meta_solved
                and puzzle.secret_answer_normalized == guess_text_normalized
            ):
                logger.info(
                    "Supermeta secret answer submitted before solving secret meta.",
                    event="guess_not_ready",
                )
                # Mark that user has submitted supermeta secret early
                state.submitted_supermeta_secret_early = True
                state.save(update_fields=["submitted_supermeta_secret_early", "updated_at"])
                if should_notify_guesses() or should_notify_solves():
                    discord_message = (
                        f"⚠️ Team **{user.team_name}** submitted secret answer for supermeta "
                        f"**{puzzle.title}** before solving the secret meta: "
                        f"`{guess_text}` → NOT READY"
                    )
                    post_message_to_discord_on_commit(discord_message)
                return GuessResult(
                    evaluation=NOT_READY,
                    message=GUESS_RESPONSE_DEFAULT_MESSAGES[NOT_READY],
                    guesses_available_count=guesses_available_count,
                )

        ## PROCESS GUESS

        # Check if guess matches intermediate answers
        for intermediate_answer in puzzle.intermediate_answers.all():
            if intermediate_answer.answer_normalized == guess_text_normalized:
                evaluation = GuessEvaluation.INTERMEDIATE
                label = intermediate_answer.label
                if intermediate_answer.message:
                    message = intermediate_answer.message
                else:
                    message = GUESS_RESPONSE_DEFAULT_MESSAGES[evaluation]
                break
        else:
            # Check if guess matches secret answer
            if puzzle.secret_answer and puzzle.secret_answer_normalized == guess_text_normalized:
                evaluation = GuessEvaluation.SECRET
            # Check if guess matches regular answer
            elif puzzle.answer_normalized == guess_text_normalized:
                evaluation = GuessEvaluation.CORRECT
            else:
                evaluation = GuessEvaluation.INCORRECT
            label = ""
            message = GUESS_RESPONSE_DEFAULT_MESSAGES[evaluation]

        logger.info(f"Guess was '{evaluation}'.", evaluation=evaluation)

        guess = Guess(
            user=user,
            puzzle=puzzle,
            text=guess_text,
            text_normalized=guess_text_normalized,
            evaluation=evaluation,
            label=label,
        )
        guess.full_clean()
        guess.save()

        # Post guess to Organizers Discord if enabled
        if should_notify_guesses() or (
            puzzle.is_secret_meta and should_notify_secret_meta_guesses()
        ):
            discord_message = (
                f"{GUESS_EVALUATION_EMOJI[evaluation]} "
                f"Team **{user.team_name}** submitted guess for puzzle "
                f"**{puzzle.title}**: `{guess.text}` → {evaluation.value}"
            )
            post_message_to_discord_on_commit(discord_message)

        guess_result = GuessResult(
            evaluation=evaluation,
            message=message,
            guesses_available_count=guesses_available_count,
        )

        ## PROCESS POST-GUESS ACTIONS

        if evaluation == GuessEvaluation.CORRECT:
            solve = Solve(user=user, puzzle=puzzle, is_secret=False)
            solve.full_clean()
            solve.save()

            logger.info(
                f"Team '{user.team_name}' ({user.username}) solved puzzle '{puzzle}'!",
                event="puzzle_solved",
            )

            # Post solve to Organizers Discord if enabled
            if should_notify_solves():
                discord_message = f"✅ Team **{user.team_name}** solved puzzle **{puzzle.title}**!"
                post_message_to_discord_on_commit(discord_message)

            if puzzle.is_meta:
                # Increment meta solve count
                state = user.puzzle_state
                state.meta_solve_count += 1
                state.save(update_fields=["meta_solve_count"])

                # Check for supermeta unlock
                if state.meta_solve_count >= SUPERMETA_UNLOCK_META_SOLVE_COUNT:
                    _, guess_result.unlocked_supermeta = supermeta_unlock(user)
            elif puzzle.is_secret_meta:
                # Mark secret meta as solved
                _, secret_meta_first_solve = secret_meta_mark_solved(user)
                if not secret_meta_first_solve and not is_supertester(user):
                    logger.error(
                        f"Team '{user.team_name}' ({user.username}) solved secret meta but it "
                        "was already marked solved.",
                        event="secret_meta_solve_already_solved",
                    )
            elif puzzle.is_supermeta:
                _, guess_result.solved_supermeta = supermeta_mark_solved(user)

        elif evaluation == GuessEvaluation.SECRET:
            solve = Solve(user=user, puzzle=puzzle, is_secret=True)
            solve.full_clean()
            solve.save()
            logger.info(
                f"Team '{user.team_name}' ({user.username}) found secret answer "
                f"for puzzle '{puzzle}'!",
                event="puzzle_secret_solved",
            )
            # Post secret solve to Organizers Discord if enabled
            if should_notify_solves():
                discord_message = (
                    f"🔍 Team **{user.team_name}** found secret answer for puzzle "
                    f"**{puzzle.title}**!"
                )
                post_message_to_discord_on_commit(discord_message)

            _, guess_result.discovered_secret = secrets_mark_discovered(user)

            state = user.puzzle_state
            # Increment secret solve count for feeders
            if puzzle.is_feeder:
                state.secret_solve_count += 1
                state.save(update_fields=["secret_solve_count"])
            # If supermeta, mark supermeta secret as solved
            elif puzzle.is_supermeta:
                _, guess_result.solved_supermeta_secret = supermeta_secret_mark_solved(user)

            # Check for secret meta unlock
            if state.secret_solve_count >= SECRET_META_UNLOCK_SOLVE_COUNT:
                _, guess_result.unlocked_secret_meta = secret_meta_unlock(user)
        elif evaluation == GuessEvaluation.INCORRECT:
            guess_result.guesses_available_count -= 1

        return guess_result


@transaction.atomic
def secrets_mark_discovered(user: User) -> tuple[UserPuzzleState, bool]:
    """Mark a user as having discovered secrets. Returns a tuple of (PuzzleState, bool) where the
    bool indicates whether this is the first time they have discovered secrets."""
    state = user.puzzle_state
    if not state.has_discovered_secrets:
        state.has_discovered_secrets = True
        state.save(update_fields=["has_discovered_secrets"])
        logger.info(
            f"Team '{user.team_name}' ({user.username}) has discovered secret answers "
            "for the first time.",
            event="secrets_discovered",
        )
        # Post unlock to Organizers Discord if enabled
        if should_notify_unlocks():
            discord_message = f"🔍 Team **{user.team_name}** has discovered secret answers!"
            post_message_to_discord_on_commit(discord_message)
        return state, True
    return state, False


@transaction.atomic
def secret_meta_unlock(user: User) -> tuple[UserPuzzleState, bool]:
    """Unlock the secret meta for a user. Returns a tuple of (PuzzleState, bool) where the bool
    indicates whether this is the first time they have unlocked the secret meta."""
    state = user.puzzle_state
    if not state.has_secret_meta_unlocked:
        state.has_secret_meta_unlocked = True
        state.save(update_fields=["has_secret_meta_unlocked"])
        logger.info(
            f"Team '{user.team_name}' ({user.username}) has unlocked the secret meta.",
            event="secret_meta_unlocked",
        )
        # Post unlock to Organizers Discord if enabled
        if should_notify_unlocks():
            discord_message = f"🔓 Team **{user.team_name}** has unlocked the secret meta!"
            post_message_to_discord_on_commit(discord_message)
        return state, True
    return state, False


@transaction.atomic
def secret_meta_mark_solved(user: User) -> tuple[UserPuzzleState, bool]:
    """Mark the secret meta as solved for a user. Returns a tuple of (PuzzleState, bool) where the
    bool indicates whether this is the first time they have solved the secret meta."""
    state = user.puzzle_state
    if not state.has_secret_meta_solved:
        state.has_secret_meta_solved = True
        state.save(update_fields=["has_secret_meta_solved"])
        logger.info(
            f"Team '{user.team_name}' ({user.username}) has solved the secret meta.",
            event="secret_meta_solved",
        )
        return state, True
    return state, False


@transaction.atomic
def supermeta_unlock(user: User) -> tuple[UserPuzzleState, bool]:
    """Unlock the supermeta for a user. Returns a tuple of (PuzzleState, bool) where the bool
    indicates whether this is the first time they have unlocked the supermeta."""
    state = user.puzzle_state
    if not state.has_supermeta_unlocked:
        state.has_supermeta_unlocked = True
        state.save(update_fields=["has_supermeta_unlocked"])
        logger.info(
            f"Team '{user.team_name}' ({user.username}) has unlocked the supermeta.",
            event="supermeta_unlocked",
        )
        # Post unlock to Organizers Discord if enabled
        if should_notify_unlocks():
            discord_message = f"🔓 Team **{user.team_name}** has unlocked the supermeta!"
            post_message_to_discord_on_commit(discord_message)
        return state, True
    return state, False


@transaction.atomic
def supermeta_mark_solved(user: User) -> tuple[UserPuzzleState, bool]:
    """Mark the supermeta as solved for a user. Returns a tuple of (PuzzleState, bool) where the
    bool indicates whether this is the first time they have solved the supermeta."""
    state = user.puzzle_state
    if not state.has_supermeta_solved:
        state.has_supermeta_solved = True
        state.save(update_fields=["has_supermeta_solved"])
        logger.info(
            f"Team '{user.team_name}' ({user.username}) has solved the supermeta.",
            event="supermeta_solved",
        )
        return state, True
    return state, False


@transaction.atomic
def supermeta_secret_mark_solved(user: User) -> tuple[UserPuzzleState, bool]:
    """Mark the supermeta secret as solved for a user. Returns a tuple of (PuzzleState, bool)
    where the bool indicates whether this is the first time they have solved the supermeta
    secret."""
    state = user.puzzle_state
    if not state.has_supermeta_secret_solved:
        state.has_supermeta_secret_solved = True
        state.save(update_fields=["has_supermeta_secret_solved"])
        logger.info(
            f"Team '{user.team_name}' ({user.username}) has solved the supermeta secret.",
            event="supermeta_secret_solved",
        )
        return state, True
    return state, False


@transaction.atomic
def discovered_secrets_toggle(user: User):
    """Toggle the discovered secrets status for a user."""
    if not is_tester(user):
        raise PermissionDenied
    state = user.puzzle_state
    state.has_discovered_secrets = not state.has_discovered_secrets
    state.save(update_fields=["has_discovered_secrets"])
    logger.info(
        f"Tester '{user.team_name}' ({user.username}) has toggled their discovered secrets status "
        f"to {state.has_discovered_secrets}.",
        event="discovered_secrets_toggle",
    )
    return state


@transaction.atomic
def secret_meta_toggle_unlock(user: User):
    """Toggle the secret meta unlock status for a user."""
    if not is_tester(user):
        raise PermissionDenied
    state = user.puzzle_state
    state.has_secret_meta_unlocked = not state.has_secret_meta_unlocked
    state.save(update_fields=["has_secret_meta_unlocked"])
    logger.info(
        f"Tester '{user.team_name}' ({user.username}) has toggled their secret meta unlock status "
        f"to {state.has_secret_meta_unlocked}.",
        event="secret_meta_toggle_unlock",
    )
    return state


@transaction.atomic
def secret_meta_toggle_solved(user: User):
    """Toggle the secret meta solved status for a user."""
    if not is_tester(user):
        raise PermissionDenied
    state = user.puzzle_state
    state.has_secret_meta_solved = not state.has_secret_meta_solved
    state.save(update_fields=["has_secret_meta_solved"])
    logger.info(
        f"Tester '{user.team_name}' ({user.username}) has toggled their secret meta solved status "
        f"to {state.has_secret_meta_solved}.",
        event="secret_meta_toggle_solved",
    )
    return state


@transaction.atomic
def supermeta_toggle_unlock(user: User):
    """Toggle the supermeta unlock status for a user."""
    if not is_tester(user):
        raise PermissionDenied
    state = user.puzzle_state
    state.has_supermeta_unlocked = not state.has_supermeta_unlocked
    state.save(update_fields=["has_supermeta_unlocked"])
    logger.info(
        f"Tester '{user.team_name}' ({user.username}) has toggled their supermeta unlock status "
        f"to {state.has_supermeta_unlocked}.",
        event="supermeta_toggle_unlock",
    )
    return state


def puzzle_stats_calculate(puzzles: Iterable[Puzzle]) -> dict[int, PuzzleStats]:
    """Calculate solve and guess statistics for given puzzles."""

    puzzle_ids = [p.id for p in puzzles]
    if not puzzle_ids:
        return {}
    stats: dict[int, dict[str, int]] = {
        puzzle_id: {
            "num_solves": 0,
            "num_secret_solves": 0,
            "num_any_solves": 0,
            "num_incorrect_guesses": 0,
        }
        for puzzle_id in puzzle_ids
    }

    solve_rows = (
        Solve.objects.filter(puzzle_id__in=puzzle_ids, user__is_participant=True)
        .values("puzzle_id")
        .annotate(
            num_solves=Count("id", filter=Q(is_secret=False)),
            num_secret_solves=Count("id", filter=Q(is_secret=True)),
            num_any_solves=Count("user_id", distinct=True),
        )
    )
    for row in solve_rows:
        record = stats[row["puzzle_id"]]
        record["num_solves"] = row["num_solves"]
        record["num_secret_solves"] = row["num_secret_solves"]
        record["num_any_solves"] = row["num_any_solves"]

    guess_rows = (
        Guess.objects.filter(
            puzzle_id__in=puzzle_ids,
            user__is_participant=True,
            evaluation=GuessEvaluation.INCORRECT,
        )
        .values("puzzle_id")
        .annotate(num_incorrect_guesses=Count("id"))
    )
    for row in guess_rows:
        stats[row["puzzle_id"]]["num_incorrect_guesses"] = row["num_incorrect_guesses"]

    return {puzzle_id: PuzzleStats(**values) for puzzle_id, values in stats.items()}


def team_stats_calculate() -> TeamStats:
    participants = User.objects.filter(is_participant=True)

    agg_users = participants.aggregate(
        num_registered=Count("id", distinct=True),
        num_discovered_secrets=Count(
            "id",
            filter=Q(puzzle_state__has_discovered_secrets=True),
            distinct=True,
        ),
        num_unlocked_secret_meta=Count(
            "id",
            filter=Q(puzzle_state__has_secret_meta_unlocked=True),
            distinct=True,
        ),
        num_solved_secret_meta=Count(
            "id",
            filter=Q(puzzle_state__has_secret_meta_solved=True),
            distinct=True,
        ),
        num_solved_meta_any=Count(
            "id",
            filter=Q(puzzle_state__meta_solve_count__gt=0),
            distinct=True,
        ),
        num_unlocked_supermeta=Count(
            "id",
            filter=Q(puzzle_state__has_supermeta_unlocked=True),
            distinct=True,
        ),
        num_solved_supermeta=Count(
            "id",
            filter=Q(puzzle_state__has_supermeta_solved=True),
            distinct=True,
        ),
        num_solved_supermeta_secret=Count(
            "id",
            filter=Q(puzzle_state__has_supermeta_secret_solved=True),
            distinct=True,
        ),
    )

    num_guessed_any = (
        participants.annotate(has_guess=Exists(Guess.objects.filter(user_id=OuterRef("pk"))))
        .filter(has_guess=True)
        .count()
    )

    num_solved_any = (
        participants.annotate(has_solve=Exists(Solve.objects.filter(user_id=OuterRef("pk"))))
        .filter(has_solve=True)
        .count()
    )

    now = timezone.now()

    # All currently available feeder puzzles
    available_feeders = Puzzle.objects.filter(
        puzzle_type=PuzzleType.FEEDER,
        available_at__lt=now,
    )
    available_feeders_yesterday = Puzzle.objects.filter(
        puzzle_type=PuzzleType.FEEDER,
        available_at__lt=now - timezone.timedelta(days=1),
    )
    num_available_feeders = available_feeders.count()
    num_available_feeders_yesterday = available_feeders_yesterday.count()

    if num_available_feeders == 0:
        # If nothing is available yet, everyone who’s a participant is up to date
        num_up_to_date = participants.count()
        num_up_to_date_yesterday = num_up_to_date
    else:
        # Count how many available feeders each participant has solved (non-secret)
        participants_with_counts = participants.annotate(
            num_solved_feeders=Count(
                "solves",
                filter=Q(
                    solves__is_secret=False,
                    solves__puzzle__puzzle_type=PuzzleType.FEEDER,
                    solves__puzzle__available_at__lt=now,
                ),
                distinct=True,
            )
        )
        participants_with_counts_yesterday = participants.annotate(
            num_solved_feeders=Count(
                "solves",
                filter=Q(
                    solves__is_secret=False,
                    solves__puzzle__puzzle_type=PuzzleType.FEEDER,
                    solves__puzzle__available_at__lt=now - timezone.timedelta(days=1),
                ),
                distinct=True,
            )
        )

        # Users whose solved-feeder count matches the number of available feeders
        num_up_to_date = participants_with_counts.filter(
            num_solved_feeders=num_available_feeders
        ).count()
        # Users whose solved-feeder count through yesterday matches the number of available feeders
        num_up_to_date_yesterday = participants_with_counts_yesterday.filter(
            num_solved_feeders=num_available_feeders_yesterday
        ).count()

    stats = TeamStats(
        num_registered=agg_users["num_registered"],
        num_guessed_any=num_guessed_any,
        num_solved_any=num_solved_any,
        num_up_to_date_yesterday=num_up_to_date_yesterday,
        num_up_to_date=num_up_to_date,
        num_solved_meta_any=agg_users["num_solved_meta_any"],
        num_unlocked_supermeta=agg_users["num_unlocked_supermeta"],
        num_solved_supermeta=agg_users["num_solved_supermeta"],
        num_discovered_secrets=agg_users["num_discovered_secrets"],
        num_unlocked_secret_meta=agg_users["num_unlocked_secret_meta"],
        num_solved_secret_meta=agg_users["num_solved_secret_meta"],
        num_solved_supermeta_secret=agg_users["num_solved_supermeta_secret"],
    )
    return stats
