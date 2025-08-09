from typing import Iterable

from django.db import transaction
from loguru import logger

from huntsite.puzzles.models import Guess, GuessEvaluation, Puzzle, PuzzleType, Solve
from huntsite.puzzles.utils import normalize_answer
from huntsite.users.models import User

ALREADY_SUBMITTED = object()
"""Sentinel object to indicate that a guess has already been submitted."""


def guess_list_for_puzzle_and_user(puzzle: Puzzle, user: User) -> Iterable[Guess]:
    """Function to return all guesses for a puzzle by a team."""
    return Guess.objects.filter(puzzle=puzzle, user=user).order_by("-created_at")


GUESS_RESPONSE_DEFAULT_MESSAGES = {
    GuessEvaluation.CORRECT: "Correct! 🎉",
    GuessEvaluation.INCORRECT: "Incorrect.",
    GuessEvaluation.INTERMEDIATE: "You got an intermediate answer!",
    GuessEvaluation.SECRET: "You found a secret answer!",
    ALREADY_SUBMITTED: "You've already submitted that guess.",
}


@transaction.atomic
def guess_submit(puzzle: Puzzle, user: User, guess_text: str) -> tuple[GuessEvaluation, str]:
    """Function to handle the submission of a guess to a puzzle."""
    logger.trace(
        "Team '{user.team_name}' submitted guess for puzzle {puzzle}: {guess}",
        user=user,
        puzzle=puzzle,
        guess=guess_text,
    )

    guess_text_normalized = normalize_answer(guess_text)

    # Check if guess already exists
    if Guess.objects.filter(
        user=user, puzzle=puzzle, text_normalized=guess_text_normalized
    ).exists():
        logger.trace("Guess was 'already_submitted'.")
        return ALREADY_SUBMITTED, GUESS_RESPONSE_DEFAULT_MESSAGES[ALREADY_SUBMITTED]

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
        if puzzle.secret_answer and puzzle.secret_answer_normalized == guess_text_normalized:
            evaluation = GuessEvaluation.SECRET
        elif puzzle.answer_normalized == guess_text_normalized:
            evaluation = GuessEvaluation.CORRECT
        else:
            evaluation = GuessEvaluation.INCORRECT
        label = ""
        message = GUESS_RESPONSE_DEFAULT_MESSAGES[evaluation]

    logger.trace("Guess was '{evaluation}'.", evaluation=evaluation)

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

    if evaluation == GuessEvaluation.CORRECT:
        solve = Solve(user=user, puzzle=puzzle, is_secret=False)
        solve.full_clean()
        solve.save()

        logger.info("Team '{user.team_name}' solved puzzle '{puzzle}'!", user=user, puzzle=puzzle)

        if puzzle.puzzle_type == PuzzleType.META:
            # Increment meta solve count
            state = user.puzzle_state
            state.meta_solve_count += 1
            state.save(update_fields=["meta_solve_count"])

            # Check for supermeta unlock
            if state.meta_solve_count >= 4:
                supermeta_unlock(user)

    elif evaluation == GuessEvaluation.SECRET:
        solve = Solve(user=user, puzzle=puzzle, is_secret=True)
        solve.full_clean()
        solve.save()
        logger.info(
            "Team '{user.team_name}' found secret answer for puzzle '{puzzle}'!",
            user=user,
            puzzle=puzzle,
        )
        mark_discovered_secrets(user)

        # Increment secret solve count
        state = user.puzzle_state
        state.secret_solve_count += 1
        state.save(update_fields=["secret_solve_count"])

        # Check for secret meta unlock
        if state.secret_solve_count >= 3:
            secret_meta_unlock(user)

    return evaluation, message


@transaction.atomic
def mark_discovered_secrets(user: User):
    """Mark a user as having discovered secrets."""
    state = user.puzzle_state
    if not state.has_discovered_secrets:
        state.has_discovered_secrets = True
        state.save(update_fields=["has_discovered_secrets"])
        logger.info(
            "Team '{user.team_name}' has discovered secret answers for the first time.",
            user=user,
        )
    return state


@transaction.atomic
def secret_meta_unlock(user: User):
    """Unlock the secret meta for a user."""
    state = user.puzzle_state
    if not state.has_secret_meta_unlocked:
        state.has_secret_meta_unlocked = True
        state.save(update_fields=["has_secret_meta_unlocked"])
        logger.info(
            "Team '{user.team_name}' has unlocked the secret meta.",
            user=user,
        )
    return state


@transaction.atomic
def supermeta_unlock(user: User):
    """Unlock the supermeta for a user."""
    state = user.puzzle_state
    if not state.has_supermeta_unlocked:
        state.has_supermeta_unlocked = True
        state.save(update_fields=["has_supermeta_unlocked"])
        logger.info(
            "Team '{user.team_name}' has unlocked the supermeta.",
            user=user,
        )
    return state


def solve_list_for_user(user: User) -> Iterable[Solve]:
    """Function to return all solves by a team."""
    return user.solve_set.order_by("-created_at")
