import pytest

from huntsite.puzzles.factories import (
    FeederPuzzleFactory,
    MetaPuzzleFactory,
    SecretMetaPuzzleFactory,
    SuperMetaPuzzleFactory,
)
from huntsite.puzzles.models import Guess, Solve
from huntsite.puzzles.services import (
    guess_list_for_puzzle_and_user,
    guess_submit,
    solve_list_for_user,
)
from huntsite.teams.factories import UserFactory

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
def test_guess_submit(puzzle_factory):
    """guess_submit should create a guess and mark the puzzle as solved if correct."""
    puzzle = puzzle_factory(answer="SUPER CORRECT ANSWER")
    user = UserFactory()

    # No guesses should exist
    assert not Guess.objects.filter(puzzle=puzzle, user=user).exists()
    assert not Solve.objects.filter(puzzle=puzzle, user=user).exists()

    guess_submit(puzzle, user, "WRONG ANSWER")
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 1
    assert not Solve.objects.filter(puzzle=puzzle, user=user).exists()

    guess_submit(puzzle, user, "STILL WRONG ANSWER")
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 2
    assert not Solve.objects.filter(puzzle=puzzle, user=user).exists()

    # Duplicated guess
    guess_submit(puzzle, user, "STILL WRONG ANSWER")
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 2
    assert not Solve.objects.filter(puzzle=puzzle, user=user).exists()

    guess_submit(puzzle, user, "SUPER CORRECT ANSWER")
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 3
    assert Solve.objects.filter(puzzle=puzzle, user=user).exists()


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
    guess_submit(puzzle, user1, "SUPER SECRET ANSWER")
    assert Guess.objects.filter(puzzle=puzzle, user=user1).count() == 3
    assert Solve.objects.filter(puzzle=puzzle, user=user1, is_secret=False).exists()
    assert Solve.objects.filter(puzzle=puzzle, user=user1, is_secret=True).exists()

    user2 = UserFactory()

    # No guesses should exist
    assert not Guess.objects.filter(puzzle=puzzle, user=user2).exists()
    assert not Solve.objects.filter(puzzle=puzzle, user=user2).exists()

    # Secret answer
    guess_submit(puzzle, user2, "SUPER SECRET ANSWER")
    assert Guess.objects.filter(puzzle=puzzle, user=user2).count() == 1
    assert not Solve.objects.filter(puzzle=puzzle, user=user2, is_secret=False).exists()
    assert Solve.objects.filter(puzzle=puzzle, user=user2, is_secret=True).exists()

    # Correct answer
    guess_submit(puzzle, user2, "SUPER CORRECT ANSWER")
    assert Guess.objects.filter(puzzle=puzzle, user=user2).count() == 2
    assert Solve.objects.filter(puzzle=puzzle, user=user2, is_secret=False).exists()
    assert Solve.objects.filter(puzzle=puzzle, user=user2, is_secret=True).exists()


def test_solve_list_for_user():
    solved_puzzles = [FeederPuzzleFactory() for _ in range(3)]
    _ = [FeederPuzzleFactory() for _ in range(3)]  # Extra unsolved puzzles

    user = UserFactory()

    # No solves should exist
    solve_list_for_user(user).count() == 0

    for puzzle in solved_puzzles:
        guess_submit(puzzle, user, puzzle.answer)
    assert solve_list_for_user(user).count() == 3
    # reverse order of solving
    assert [solve.puzzle for solve in solve_list_for_user(user)] == solved_puzzles[::-1]
