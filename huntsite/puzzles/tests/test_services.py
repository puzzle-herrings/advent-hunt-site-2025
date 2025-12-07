from datetime import timedelta
from unittest.mock import Mock

import pytest

from huntsite.puzzles.factories import (
    FeederPuzzleFactory,
    MetaPuzzleFactory,
    SecretMetaPuzzleFactory,
    SuperMetaPuzzleFactory,
)
from huntsite.puzzles.models import Guess, GuessEvaluation, PuzzleStats, Solve
from huntsite.puzzles.services import (
    ALREADY_SUBMITTED,
    EMPTY,
    NORMALIZED_IS_EMPTY,
    NOT_READY,
    RATE_LIMIT_EXCEEDED,
    guess_get_available_count,
    guess_list_for_puzzle_and_user,
    guess_submit,
    puzzle_stats_calculate,
    secret_meta_mark_solved,
    secret_meta_unlock,
    secrets_mark_discovered,
    supermeta_unlock,
)
from huntsite.users.factories import UserFactory

pytestmark = pytest.mark.django_db


parametrize_puzzle_factories = pytest.mark.parametrize(
    "puzzle_factory",
    [
        FeederPuzzleFactory,
        MetaPuzzleFactory,
        SuperMetaPuzzleFactory,
        SecretMetaPuzzleFactory,
    ],
)


@parametrize_puzzle_factories
def test_guess_list_for_puzzle_and_user(puzzle_factory):
    """guess_list_for_puzzle_and_user should return all guesses for a puzzle by a team."""
    puzzle = puzzle_factory()
    user = UserFactory()

    # No guesses should exist
    assert not Guess.objects.filter(puzzle=puzzle, user=user).exists()
    assert guess_list_for_puzzle_and_user(puzzle, user).count() == 0

    # Create some guesses
    guess_submit(puzzle, user, "GUESS ONE")
    guess_submit(puzzle, user, "GUESS TWO")
    guess_submit(puzzle, user, "GUESS THREE")
    # Irelevant guess
    guess_submit(FeederPuzzleFactory(), user, "IRRELEVANT")

    # Check that the guesses are returned in the correct order
    guesses = guess_list_for_puzzle_and_user(puzzle, user)
    assert guesses.count() == 3
    assert [guess.text for guess in guesses] == ["GUESS THREE", "GUESS TWO", "GUESS ONE"]


@parametrize_puzzle_factories
def test_guesses_available_count(puzzle_factory):
    """guess_get_available_count should return the correct number of available guesses."""
    puzzle = puzzle_factory(
        guess_limit_count=3,
        guess_limit_hours=1,
        intermediate_answers=["KEEP GOING"],
        answer="CORRECT",
        secret_answer="SECRET",
    )
    user = UserFactory()

    # No guesses should exist
    assert not Guess.objects.filter(puzzle=puzzle, user=user).exists()

    guess_submit(puzzle, user, "GUESS ONE")
    assert guess_get_available_count(puzzle, user) == 2

    guess_submit(puzzle, user, "GUESS TWO")
    assert guess_get_available_count(puzzle, user) == 1

    guess_submit(puzzle, user, "KEEP GOING")  # Intermediate answer, should not count
    assert guess_get_available_count(puzzle, user) == 1

    guess_submit(puzzle, user, "CORRECT")  # Correct answer, should not count
    assert guess_get_available_count(puzzle, user) == 1

    guess_submit(puzzle, user, "SECRET")  # Secret answer, should not count
    assert guess_get_available_count(puzzle, user) == 1

    guess_submit(puzzle, user, "GUESS THREE")
    assert guess_get_available_count(puzzle, user) == 0

    # Change the created_at timestamp of the first guess to be more than an hour ago
    first_guess = Guess.objects.filter(puzzle=puzzle, user=user).earliest("created_at")
    first_guess.created_at -= timedelta(hours=1, minutes=1)
    first_guess.save()

    assert guess_get_available_count(puzzle, user) == 1


@parametrize_puzzle_factories
def test_guess_submit(puzzle_factory):
    """guess_submit should create a guess and mark the puzzle as solved if correct."""
    puzzle = puzzle_factory(answer="SUPER CORRECT ANSWER")
    user = UserFactory()

    # No guesses should exist
    assert not Guess.objects.filter(puzzle=puzzle, user=user).exists()
    assert not Solve.objects.filter(puzzle=puzzle, user=user).exists()

    result = guess_submit(puzzle, user, "WRONG ANSWER")
    assert result.evaluation == GuessEvaluation.INCORRECT
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 1
    assert not Solve.objects.filter(puzzle=puzzle, user=user).exists()

    result = guess_submit(puzzle, user, "STILL WRONG ANSWER")
    assert result.evaluation == GuessEvaluation.INCORRECT
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 2
    assert not Solve.objects.filter(puzzle=puzzle, user=user).exists()

    # Duplicated guess
    result = guess_submit(puzzle, user, "STILL WRONG ANSWER")
    assert result.evaluation == ALREADY_SUBMITTED
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 2
    assert not Solve.objects.filter(puzzle=puzzle, user=user).exists()

    result = guess_submit(puzzle, user, "SUPER CORRECT ANSWER")
    assert result.evaluation == GuessEvaluation.CORRECT
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 3
    assert Solve.objects.filter(puzzle=puzzle, user=user).exists()


@parametrize_puzzle_factories
def test_guess_rate_limit(puzzle_factory):
    """guess_submit should enforce rate limiting."""
    puzzle = puzzle_factory(answer="CORRECT ANSWER", guess_limit_count=2, guess_limit_hours=1)
    user = UserFactory()

    # No guesses should exist
    assert not Guess.objects.filter(puzzle=puzzle, user=user).exists()

    # First guess
    result = guess_submit(puzzle, user, "WRONG ANSWER")
    assert result.evaluation != RATE_LIMIT_EXCEEDED
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 1

    # Second guess
    result = guess_submit(puzzle, user, "ANOTHER WRONG ANSWER")
    assert result.evaluation != RATE_LIMIT_EXCEEDED
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 2

    # Third guess should be rate limited
    result = guess_submit(puzzle, user, "YET ANOTHER WRONG ANSWER")
    assert result.evaluation == RATE_LIMIT_EXCEEDED
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 2

    # Another try should be rate limited
    result = guess_submit(puzzle, user, "CORRECT ANSWER")
    assert result.evaluation == RATE_LIMIT_EXCEEDED
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 2

    # Now change the created_at timestamp of the first guess to be more than an hour ago
    first_guess = Guess.objects.filter(puzzle=puzzle, user=user).earliest("created_at")
    first_guess.created_at -= timedelta(hours=1, minutes=1)
    first_guess.save()

    # Now the user should be able to make another guess
    result = guess_submit(puzzle, user, "CORRECT ANSWER")
    assert result.evaluation == GuessEvaluation.CORRECT
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 3

    # Correct answer didn't count against rate limit, so another guess should be allowed
    result = guess_submit(puzzle, user, "WHY AM I STILL GUESSING")
    assert result.evaluation == GuessEvaluation.INCORRECT
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 4


@parametrize_puzzle_factories
def test_guess_submit_empty(puzzle_factory):
    """guess_submit should handle empty guesses appropriately."""
    puzzle = puzzle_factory(
        answer="SUPER CORRECT ANSWER", guess_limit_count=3, guess_limit_hours=1
    )
    user = UserFactory()

    # No guesses should exist
    assert not Guess.objects.filter(puzzle=puzzle, user=user).exists()

    # Empty guess
    result = guess_submit(puzzle, user, "")
    assert result.evaluation == EMPTY
    assert result.guesses_available_count == 3
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 0

    # Guess with only whitespace
    result = guess_submit(puzzle, user, "     ")
    assert result.evaluation == EMPTY
    assert result.guesses_available_count == 3
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 0

    # Valid incorrect guess after empty guesses
    result = guess_submit(puzzle, user, "WRONG ANSWER")
    assert result.evaluation == GuessEvaluation.INCORRECT
    assert result.guesses_available_count == 2
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 1

    # Valid correct guess after empty guesses
    result = guess_submit(puzzle, user, "SUPER CORRECT ANSWER")
    assert result.evaluation == GuessEvaluation.CORRECT
    assert result.guesses_available_count == 2
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 2


@parametrize_puzzle_factories
def test_guess_submit_only_nonalpha(puzzle_factory):
    """guess_submit should handle guesses with only non-alphabetic characters appropriately."""
    puzzle = puzzle_factory(
        answer="SUPER CORRECT ANSWER", guess_limit_count=3, guess_limit_hours=1
    )
    user = UserFactory()

    # No guesses should exist
    assert not Guess.objects.filter(puzzle=puzzle, user=user).exists()

    # Guess with only numbers
    result = guess_submit(puzzle, user, "1234567890")
    assert result.evaluation == NORMALIZED_IS_EMPTY
    assert result.guesses_available_count == 3
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 0

    # Guess with only special characters
    result = guess_submit(puzzle, user, "!@#$%^&*()")
    assert result.evaluation == NORMALIZED_IS_EMPTY
    assert result.guesses_available_count == 3
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 0

    # Guess with mixed non-alphabetic characters
    result = guess_submit(puzzle, user, "123!@# $$$")
    assert result.evaluation == NORMALIZED_IS_EMPTY
    assert result.guesses_available_count == 3
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 0

    # Valid incorrect guess with mixed non-alphabetic and alphabetic
    result = guess_submit(puzzle, user, "WRONG ANSWER!!! 123")
    assert result.evaluation == GuessEvaluation.INCORRECT
    assert result.guesses_available_count == 2
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 1

    # Valid correct guess after non-alphabetic guesses
    result = guess_submit(puzzle, user, "SUPER CORRECT ANSWER")
    assert result.evaluation == GuessEvaluation.CORRECT
    assert result.guesses_available_count == 2
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 2


@parametrize_puzzle_factories
def test_guess_submit_intermediate_answer(puzzle_factory):
    """guess_submit should create a guess and not mark the puzzle for intermediate answer."""
    puzzle = puzzle_factory(
        answer="SUPER CORRECT ANSWER",
        intermediate_answers=["KEEP GOING", "STAY THE COURSE"],
    )
    user = UserFactory()

    # No guesses should exist
    assert not Guess.objects.filter(puzzle=puzzle, user=user).exists()
    assert not Solve.objects.filter(puzzle=puzzle, user=user).exists()

    guess_submit(puzzle, user, "WRONG ANSWER")
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 1
    assert not Solve.objects.filter(puzzle=puzzle, user=user).exists()

    # Intermediate answer
    guess_submit(puzzle, user, "KEEP GOING")
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 2
    assert not Solve.objects.filter(puzzle=puzzle, user=user).exists()

    # Other intermediate answer
    guess_submit(puzzle, user, "STAY THE COURSE")
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 3
    assert not Solve.objects.filter(puzzle=puzzle, user=user).exists()

    # Correct answer
    guess_submit(puzzle, user, "SUPER CORRECT ANSWER")
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 4
    assert Solve.objects.filter(puzzle=puzzle, user=user).exists()


@parametrize_puzzle_factories
def test_guess_submit_secret_answer(puzzle_factory):
    """guess_submit should create a guess and mark the puzzle as solved for correct regular and
    secret answers appropriately."""
    puzzle = puzzle_factory(
        answer="SUPER CORRECT ANSWER",
        secret_answer="SUPER SECRET ANSWER",
    )
    user1 = UserFactory()

    # No guesses should exist
    assert not Guess.objects.filter(puzzle=puzzle, user=user1).exists()
    assert not Solve.objects.filter(puzzle=puzzle, user=user1).exists()

    guess_submit(puzzle, user1, "WRONG ANSWER")
    assert Guess.objects.filter(puzzle=puzzle, user=user1).count() == 1
    assert not Solve.objects.filter(puzzle=puzzle, user=user1).exists()

    # Correct answer
    guess_submit(puzzle, user1, "SUPER CORRECT ANSWER")
    assert Guess.objects.filter(puzzle=puzzle, user=user1).count() == 2
    assert Solve.objects.filter(puzzle=puzzle, user=user1, is_secret=False).exists()
    assert not Solve.objects.filter(puzzle=puzzle, user=user1, is_secret=True).exists()

    # Secret answer
    if puzzle.is_supermeta:
        secret_meta_mark_solved(user1)
    guess_submit(puzzle, user1, "SUPER SECRET ANSWER")
    assert Guess.objects.filter(puzzle=puzzle, user=user1).count() == 3
    assert Solve.objects.filter(puzzle=puzzle, user=user1, is_secret=False).exists()
    assert Solve.objects.filter(puzzle=puzzle, user=user1, is_secret=True).exists()

    user2 = UserFactory()

    # No guesses should exist
    assert not Guess.objects.filter(puzzle=puzzle, user=user2).exists()
    assert not Solve.objects.filter(puzzle=puzzle, user=user2).exists()

    # Secret answer
    if puzzle.is_supermeta:
        secret_meta_mark_solved(user2)
    guess_submit(puzzle, user2, "SUPER SECRET ANSWER")
    assert Guess.objects.filter(puzzle=puzzle, user=user2).count() == 1
    assert not Solve.objects.filter(puzzle=puzzle, user=user2, is_secret=False).exists()
    assert Solve.objects.filter(puzzle=puzzle, user=user2, is_secret=True).exists()

    # Correct answer
    guess_submit(puzzle, user2, "SUPER CORRECT ANSWER")
    assert Guess.objects.filter(puzzle=puzzle, user=user2).count() == 2
    assert Solve.objects.filter(puzzle=puzzle, user=user2, is_secret=False).exists()
    assert Solve.objects.filter(puzzle=puzzle, user=user2, is_secret=True).exists()


def test_guess_submit_supermeta_secret_answer():
    supermeta = SuperMetaPuzzleFactory(
        answer="SUPER META ANSWER",
        secret_answer="SUPER SECRET META ANSWER",
    )
    user = UserFactory()

    # No guesses should exist
    assert not Guess.objects.filter(puzzle=supermeta, user=user).exists()
    assert not Solve.objects.filter(puzzle=supermeta, user=user, is_secret=False).exists()
    assert not Solve.objects.filter(puzzle=supermeta, user=user, is_secret=True).exists()

    # User tries to submit secret answer before completing secret meta
    assert user.puzzle_state.has_secret_meta_solved is False
    result = guess_submit(supermeta, user, "SUPER SECRET META ANSWER")
    assert result.evaluation is NOT_READY
    assert not result.solved_supermeta_secret
    assert not Guess.objects.filter(puzzle=supermeta, user=user).exists()
    assert not Solve.objects.filter(puzzle=supermeta, user=user, is_secret=False).exists()
    assert not Solve.objects.filter(puzzle=supermeta, user=user, is_secret=True).exists()

    # User completes secret meta
    secret_meta_mark_solved(user)
    user.puzzle_state.refresh_from_db()
    assert user.puzzle_state.has_secret_meta_solved is True
    result = guess_submit(supermeta, user, "SUPER SECRET META ANSWER")
    assert result.evaluation == GuessEvaluation.SECRET
    assert result.solved_supermeta_secret
    assert Guess.objects.filter(puzzle=supermeta, user=user).count() == 1
    assert not Solve.objects.filter(puzzle=supermeta, user=user, is_secret=False).exists()
    assert Solve.objects.filter(puzzle=supermeta, user=user, is_secret=True).exists()


def test_guess_submit_supermeta_secret_answer_early():
    """Submitting the supermeta secret answer before completing the secret meta should be tracked
    on the user-puzzle state."""
    supermeta = SuperMetaPuzzleFactory(
        answer="SUPER META ANSWER",
        secret_answer="SUPER SECRET META ANSWER",
    )
    user = UserFactory()

    # Should start as False before guesses
    assert user.puzzle_state.submitted_supermeta_secret_early is False

    # User tries to submit secret answer before completing secret meta
    result = guess_submit(supermeta, user, "SUPER SECRET META ANSWER")
    assert result.evaluation is NOT_READY
    assert not result.solved_supermeta_secret
    user.puzzle_state.refresh_from_db()
    assert user.puzzle_state.submitted_supermeta_secret_early is True

    # Another user solves the secret answer after completing secret meta
    user2 = UserFactory()
    assert user2.puzzle_state.submitted_supermeta_secret_early is False
    secret_meta_mark_solved(user2)
    guess_submit(supermeta, user2, "SUPER SECRET META ANSWER")
    user2.puzzle_state.refresh_from_db()
    assert user2.puzzle_state.submitted_supermeta_secret_early is False


@pytest.mark.django_db(transaction=True)
def test_guess_submit_notify_discord(settings, monkeypatch):
    """Using guess_submit with organizer Discord notifications enabled should run without error."""
    mock_post_message_to_discord = Mock()
    monkeypatch.setattr(
        "huntsite.organizers.services.post_message_to_discord",
        mock_post_message_to_discord,
    )
    settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED = True
    settings.ORGANIZERS_DISCORD_WEBHOOK_URL = "https://www.adventhunt.com/fake-webhook-url"
    NotificationType = settings.ENUM_NOTIFICATION_TYPE
    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = list(NotificationType)  # all types

    user = UserFactory()
    puzzle = FeederPuzzleFactory(answer="CORRECT ANSWER")

    mock_post_message_to_discord.reset_mock()
    guess_submit(puzzle, user, "WRONG ANSWER")
    assert mock_post_message_to_discord.called

    mock_post_message_to_discord.reset_mock()
    guess_submit(puzzle, user, "CORRECT ANSWER")
    assert mock_post_message_to_discord.called

    puzzle2 = MetaPuzzleFactory(answer="ANOTHER CORRECT ANSWER", secret_answer="SECRET ANSWER")

    mock_post_message_to_discord.reset_mock()
    guess_submit(puzzle2, user, "SECRET ANSWER")
    assert mock_post_message_to_discord.called

    mock_post_message_to_discord.reset_mock()
    supermeta_unlock(user)
    assert mock_post_message_to_discord.called

    mock_post_message_to_discord.reset_mock()
    user = UserFactory()  # Need new user, since we called in secret answer already
    secrets_mark_discovered(user)
    assert mock_post_message_to_discord.called

    mock_post_message_to_discord.reset_mock()
    secret_meta_unlock(user)
    assert mock_post_message_to_discord.called


@pytest.mark.django_db(transaction=True)
def test_guess_submit_notify_discord_secret_meta_guesses(settings, monkeypatch):
    """Notifying on secret meta guesses should only notify guesses if puzzle is secret meta."""
    mock_post_message_to_discord = Mock()
    monkeypatch.setattr(
        "huntsite.organizers.services.post_message_to_discord",
        mock_post_message_to_discord,
    )
    settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED = True
    settings.ORGANIZERS_DISCORD_WEBHOOK_URL = "https://www.adventhunt.com/fake-webhook-url"
    NotificationType = settings.ENUM_NOTIFICATION_TYPE
    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [
        NotificationType.SECRET_META_GUESSES,
        NotificationType.SOLVES,
    ]

    user = UserFactory()
    feeder = FeederPuzzleFactory(answer="FEEDER ANSWER")
    secret_meta = SecretMetaPuzzleFactory(
        answer="SECRET META ANSWER", intermediate_answers=["KEEP GOING"]
    )

    # Feeder guess, should not notify
    mock_post_message_to_discord.reset_mock()
    guess_submit(feeder, user, "WRONG ANSWER")
    assert not mock_post_message_to_discord.called

    # Feeder correct guess, should notify solve
    mock_post_message_to_discord.reset_mock()
    guess_submit(feeder, user, "FEEDER ANSWER")
    assert mock_post_message_to_discord.called

    # Secret meta intermediate guess, should notify
    mock_post_message_to_discord.reset_mock()
    guess_submit(secret_meta, user, "KEEP GOING")
    assert mock_post_message_to_discord.called

    # Secret meta wrong guess, should notify
    mock_post_message_to_discord.reset_mock()
    guess_submit(secret_meta, user, "WRONG ANSWER")
    assert mock_post_message_to_discord.called

    # Secret meta correct guess, should notify
    mock_post_message_to_discord.reset_mock()
    guess_submit(secret_meta, user, "SECRET META ANSWER")
    assert mock_post_message_to_discord.called


def test_guess_submit_guesses_available_count_displayed():
    """The guesses_available_count should be correctly displayed in the guess_submit result."""
    puzzle = FeederPuzzleFactory(
        answer="CORRECT ANSWER",
        secret_answer="SECRET ANSWER",
        intermediate_answers=["KEEP GOING"],
        guess_limit_count=2,
        guess_limit_hours=1,
    )
    user = UserFactory()

    result = guess_submit(puzzle, user, "WRONG ANSWER")
    assert result.evaluation == GuessEvaluation.INCORRECT
    assert result.guesses_available_count == 1

    result = guess_submit(puzzle, user, "KEEP GOING")
    assert result.evaluation == GuessEvaluation.INTERMEDIATE
    assert result.guesses_available_count == 1

    result = guess_submit(puzzle, user, "CORRECT ANSWER")
    assert result.evaluation == GuessEvaluation.CORRECT
    assert result.guesses_available_count == 1

    result = guess_submit(puzzle, user, "SECRET ANSWER")
    assert result.evaluation == GuessEvaluation.SECRET
    assert result.guesses_available_count == 1

    result = guess_submit(puzzle, user, "ANOTHER WRONG ANSWER")
    assert result.evaluation == GuessEvaluation.INCORRECT
    assert result.guesses_available_count == 0

    result = guess_submit(puzzle, user, "YET ANOTHER WRONG ANSWER")
    assert result.evaluation == RATE_LIMIT_EXCEEDED
    assert result.guesses_available_count == 0


def test_unlock_supermeta():
    team = UserFactory()

    feeder1 = FeederPuzzleFactory(answer="ANSWER ONE")

    meta1 = MetaPuzzleFactory(answer="META ONE")
    meta2 = MetaPuzzleFactory(answer="META TWO")
    meta3 = MetaPuzzleFactory(answer="META THREE")
    meta4 = MetaPuzzleFactory(answer="META FOUR")

    state = team.puzzle_state
    assert state.meta_solve_count == 0
    assert not state.has_supermeta_unlocked

    # Solve first meta puzzle
    guess_submit(meta1, team, meta1.answer)
    state.refresh_from_db()
    assert state.meta_solve_count == 1
    assert not state.has_supermeta_unlocked

    # Solve a feeder puzzle
    guess_submit(feeder1, team, feeder1.answer)
    state.refresh_from_db()
    assert state.meta_solve_count == 1
    assert not state.has_supermeta_unlocked

    # Solve second meta puzzle
    guess_submit(meta2, team, meta2.answer)
    state.refresh_from_db()
    assert state.meta_solve_count == 2
    assert not state.has_supermeta_unlocked

    # Solve third meta puzzle
    guess_submit(meta3, team, meta3.answer)
    state.refresh_from_db()
    assert state.meta_solve_count == 3
    assert not state.has_supermeta_unlocked

    # Solve fourth meta puzzle
    guess_submit(meta4, team, meta4.answer)
    state.refresh_from_db()
    assert state.meta_solve_count == 4
    assert state.has_supermeta_unlocked


def test_unlock_secret_meta():
    team = UserFactory()

    puzzle1 = FeederPuzzleFactory(answer="ANSWER ONE", secret_answer="SECRET ONE")
    puzzle2 = FeederPuzzleFactory(answer="ANSWER TWO", secret_answer="SECRET TWO")
    puzzle3 = FeederPuzzleFactory(answer="ANSWER THREE", secret_answer="SECRET THREE")
    puzzle4 = FeederPuzzleFactory(answer="ANSWER FOUR")

    state = team.puzzle_state
    assert state.secret_solve_count == 0
    assert not state.has_secret_meta_unlocked

    # Solve first secret answer
    guess_submit(puzzle1, team, puzzle1.secret_answer)
    state.refresh_from_db()
    assert state.secret_solve_count == 1
    assert not state.has_secret_meta_unlocked

    # Solve straight answer on puzzle2
    guess_submit(puzzle2, team, puzzle2.answer)
    state.refresh_from_db()
    assert state.secret_solve_count == 1
    assert not state.has_secret_meta_unlocked

    # Solve secret answer on puzzle2
    guess_submit(puzzle2, team, puzzle2.secret_answer)
    state.refresh_from_db()
    assert state.secret_solve_count == 2
    assert not state.has_secret_meta_unlocked

    # Solve straight answer on puzzle4
    guess_submit(puzzle4, team, puzzle4.answer)
    state.refresh_from_db()
    assert state.secret_solve_count == 2
    assert not state.has_secret_meta_unlocked

    guess_submit(puzzle3, team, puzzle3.secret_answer)
    state.refresh_from_db()
    assert state.secret_solve_count == 3
    assert state.has_secret_meta_unlocked


def test_puzzle_stats_calculate():
    puzzle1 = FeederPuzzleFactory()
    puzzle2 = FeederPuzzleFactory(
        secret_answer="SECRET ANSWER",
        intermediate_answers=["KEEP GOING"],
    )
    puzzle3 = FeederPuzzleFactory()

    users = [UserFactory() for _ in range(6)]
    admin = UserFactory(is_staff=True)
    tester = UserFactory(is_tester=True)
    organizer = UserFactory(is_organizer=True)
    inactive = UserFactory(is_active=False)
    past_tester = UserFactory(was_tester=True)

    ## Puzzle2 solves
    # 3 regular solves
    for user in users[:3]:
        guess_submit(puzzle2, user, puzzle2.answer)
    # 3 secret solves (1 overlap)
    for user in users[2:5]:
        guess_submit(puzzle2, user, puzzle2.secret_answer)
    # Non-participants shouldn't affect counts
    for user in (admin, tester, organizer, inactive, past_tester):
        guess_submit(puzzle2, user, puzzle2.answer)
        guess_submit(puzzle2, user, puzzle2.secret_answer)

    ## Incorrect guesses for puzzle2
    # 4 incorrect guesses
    for user in users[:4]:
        guess_submit(puzzle2, user, f"{puzzle2.answer} WRONG")
    # +2 more incorrect guesses from overlapping users
    for user in users[2:4]:
        guess_submit(puzzle2, user, f"{puzzle2.answer} WRONG AGAIN")
    # Other evaluations shouldn't count toward incorrect total
    guess_submit(puzzle2, users[0], "KEEP GOING")

    ## Puzzle3 solves
    # 1 participant solve
    guess_submit(puzzle3, users[0], puzzle3.answer)
    # Non-participants shouldn't affect counts
    for user in (admin, tester, organizer, inactive, past_tester):
        guess_submit(puzzle3, user, puzzle3.answer)

    ## Incorrect guesses for puzzle3
    # 4 incorrect guesses
    for user in users[1:5]:
        guess_submit(puzzle3, user, f"{puzzle3.answer} WRONG")
    # Non-participants incorrect guesses shouldn't count
    for user in (admin, tester, organizer, inactive, past_tester):
        guess_submit(puzzle3, user, f"{puzzle3.answer} WRONG AGAIN")

    stats = puzzle_stats_calculate([puzzle1, puzzle2, puzzle3])

    assert stats[puzzle1.id] == PuzzleStats(
        num_solves=0,
        num_secret_solves=0,
        num_any_solves=0,
        num_incorrect_guesses=0,
    )
    assert stats[puzzle2.id] == PuzzleStats(
        num_solves=3,
        num_secret_solves=3,
        num_any_solves=5,
        num_incorrect_guesses=6,
    )
    assert stats[puzzle3.id] == PuzzleStats(
        num_solves=1,
        num_secret_solves=0,
        num_any_solves=1,
        num_incorrect_guesses=4,
    )
