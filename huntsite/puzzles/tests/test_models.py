import string

from django.core.exceptions import ValidationError
from django.utils import timezone
import pytest

from huntsite.puzzles.factories import (
    FeederInfoFactory,
    FeederPuzzleFactory,
    MetaInfoFactory,
    MetaPuzzleFactory,
    SecretMetaInfoFactory,
    SecretMetaPuzzleFactory,
    SuperMetaInfoFactory,
    SuperMetaPuzzleFactory,
)
from huntsite.puzzles.models import (
    PUZZLE_TYPE_INFO_MODELS,
    Guess,
    GuessEvaluation,
    IntermediateAnswer,
    Puzzle,
)
from huntsite.puzzles.services import guess_submit
from huntsite.teams.factories import UserFactory
from huntsite.teams.models import AnonymousUser

pytestmark = pytest.mark.django_db


PARAMS = [
    (FeederPuzzleFactory, [MetaInfoFactory, SecretMetaInfoFactory, SuperMetaInfoFactory]),
    (MetaPuzzleFactory, [FeederInfoFactory, SecretMetaInfoFactory, SuperMetaInfoFactory]),
    (SecretMetaPuzzleFactory, [FeederInfoFactory, MetaInfoFactory, SuperMetaInfoFactory]),
    (SuperMetaPuzzleFactory, [FeederInfoFactory, MetaInfoFactory, SecretMetaInfoFactory]),
]


@pytest.mark.django_db
@pytest.mark.parametrize("puzzle_factory, bad_info_factories", PARAMS)
def test_single_puzzle_type_info(puzzle_factory, bad_info_factories):
    """
    A puzzle that already has one *Info row must reject every other *Info type.
    """
    puzzle = puzzle_factory()  # creates puzzle + the “good” info

    for info_factory in bad_info_factories:
        new_info = info_factory.build(puzzle=puzzle)
        with pytest.raises(ValidationError):
            new_info.full_clean()


def test_puzzle_manager_with_calendar_entry():
    """Custom model manager method with_calendar_entry selects related calendar_entry."""

    PuzzleFactory()

    result_without = Puzzle.objects.first()
    calendar_entry_field = Puzzle._meta.get_field("calendar_entry")
    assert not calendar_entry_field.is_cached(result_without)

    result_with = Puzzle.objects.with_calendar_entry().first()
    assert calendar_entry_field.is_cached(result_with)


def test_puzzle_manager_with_meta_info():
    """Custom model manager method with_calendar_entry selects related calendar_entry."""

    PuzzleFactory()

    result_without = Puzzle.objects.first()
    meta_info_field = Puzzle._meta.get_field("meta_info")
    assert not meta_info_field.is_cached(result_without)

    result_with = Puzzle.objects.with_meta_info().first()
    assert meta_info_field.is_cached(result_with)


def test_puzzle_manager_with_solves_by_user():
    """Custom model manager method with_solves_by_user annotates returned queryset with
    is_solved."""
    PuzzleFactory()
    user = UserFactory()

    result_without = Puzzle.objects.first()
    assert not hasattr(result_without, "is_solved")

    result_with = Puzzle.objects.with_solves_by_user(user).first()
    assert hasattr(result_with, "is_solved")
    assert not result_with.is_solved

    guess_submit(result_with, user, result_with.answer)
    result_with_after_solve = Puzzle.objects.with_solves_by_user(user).first()
    assert hasattr(result_with_after_solve, "is_solved")
    assert result_with_after_solve.is_solved

    # Anonmymous user should not have any solves
    anon_user = AnonymousUser()
    result_with_anon = Puzzle.objects.with_solves_by_user(anon_user).first()
    assert hasattr(result_with_anon, "is_solved")
    assert not result_with_anon.is_solved


def test_puzzle_manager_with_solve_stats():
    puzzle = PuzzleFactory()

    users = [UserFactory() for _ in range(5)]

    for user in users[0:3]:
        guess_submit(puzzle, user, puzzle.answer)

    assert Puzzle.objects.with_solve_stats().get(pk=puzzle.pk).num_solves == 3


def test_puzzle_manager_with_guess_stats():
    intermediate_answer = "KEEP GOING ANSWER"
    puzzle = PuzzleFactory(answer="THE ANSWER", intermediate_answers=[intermediate_answer])

    users = [UserFactory() for _ in range(5)]

    # 3 wrong guesses
    for user in users[:3]:
        guess_submit(puzzle, user, puzzle.answer + "WRONG")
    # 3 more wrong guesses
    for user in users[2 : 2 + 3]:
        guess_submit(puzzle, user, puzzle.answer + "WRONG WRONG")
    # 4 keep going guesses
    for user in users[:4]:
        guess_submit(puzzle, user, intermediate_answer)
    # 2 correct guesses
    for user in users[:2]:
        guess_submit(puzzle, user, puzzle.answer)

    # Total guesses: 12
    assert Puzzle.objects.with_guess_stats().get(pk=puzzle.pk).num_guesses == 12
    # Num incorrect guesses: 6
    assert (
        Puzzle.objects.with_guess_stats(
            annotate_name="num_incorrect_guesses", filter_evaluations=[GuessEvaluation.INCORRECT]
        )
        .get(pk=puzzle.pk)
        .num_incorrect_guesses
        == 6
    )


def test_available_puzzle_manager():
    """AvailablePuzzleManager filters out puzzles that are not available yet."""
    puzzle_avail = PuzzleFactory(available_at=timezone.now() - timezone.timedelta(days=1))
    puzzle_not_avail = PuzzleFactory(available_at=timezone.now() + timezone.timedelta(days=1))

    assert set(Puzzle.objects.all()) == {puzzle_avail, puzzle_not_avail}
    assert set(Puzzle.available.all()) == {puzzle_avail}


def test_puzzle_is_available():
    """Puzzle is_available property returns True if available_at is in the past."""
    puzzle_avail = PuzzleFactory(available_at=timezone.now() - timezone.timedelta(days=1))
    puzzle_not_avail = PuzzleFactory(available_at=timezone.now() + timezone.timedelta(days=1))

    assert puzzle_avail.is_available
    assert not puzzle_not_avail.is_available


def test_intermediate_answer_create():
    """Creating an intermediate answer should normalize the answer."""
    puzzle = PuzzleFactory()
    intermediate_answer = IntermediateAnswer(
        puzzle=puzzle,
        answer="INTERMEDIATE ANSWER",
    )
    intermediate_answer.full_clean()
    intermediate_answer.save()
    intermediate_answer.refresh_from_db()
    assert intermediate_answer.answer_normalized == "INTERMEDIATEANSWER"


def test_metapuzzle_info_final_uniqueness():
    """MetapuzzleInfo should give validation error if saving `is_final` instance if another
    already exists."""
    metapuzzle_info1 = MetapuzzleInfoFactory(is_final=True)

    # Should error
    with pytest.raises(ValidationError):
        metapuzzle_info2 = MetapuzzleInfo(puzzle=PuzzleFactory(), is_final=True)
        metapuzzle_info2.full_clean()

    # Should not error, same instance
    metapuzzle_info1.full_clean()


def test_puzzle_solve_stats_and_guess_stats():
    puzzle1 = PuzzleFactory()
    puzzle2 = PuzzleFactory()
    puzzle3 = PuzzleFactory()

    users = [UserFactory() for _ in range(10)]
    admin = UserFactory(is_staff=True)
    tester = UserFactory(is_tester=True)
    inactive = UserFactory(is_active=False)

    # puzzle1 has no solves, no guesses

    # puzzle2 has 5 solves, 10 guesses
    for i in range(2):
        guess_submit(puzzle2, users[0], puzzle2.answer + string.ascii_uppercase[i])
    for i in range(3):
        guess_submit(puzzle2, users[-1], puzzle2.answer + string.ascii_uppercase[i])
    for user in users[:5]:
        guess_submit(puzzle2, user, puzzle2.answer)

    # puzzle3 has 1 solve, 8 guesses, and additional guesses from inactive/admin/tester users
    for i in range(7):
        guess_submit(puzzle3, users[i], puzzle3.answer + string.ascii_uppercase[i])
    guess_submit(puzzle3, users[-1], puzzle3.answer)
    for user in (admin, tester, inactive):
        guess_submit(puzzle3, user, puzzle3.answer + "WRONG")
        guess_submit(puzzle3, user, puzzle3.answer)

    puzzles = (
        Puzzle.objects.with_calendar_entry()
        .with_solve_stats()
        .with_guess_stats()
        .order_by("id")
        .all()
    )
    assert puzzles[0].id == puzzle1.id
    assert puzzles[0].num_solves == 0
    assert puzzles[0].num_guesses == 0
    assert puzzles[1].id == puzzle2.id
    assert puzzles[1].num_solves == 5
    assert puzzles[1].num_guesses == 10
    assert puzzles[2].id == puzzle3.id
    assert puzzles[2].num_solves == 1
    assert puzzles[2].num_guesses == 8


def test_guess_default_label():
    user = UserFactory()
    puzzle = PuzzleFactory(answer="ANSWER")

    # Returns a value
    for evaluation in GuessEvaluation:
        assert evaluation.default_label

        guess = Guess(
            user=user,
            puzzle=puzzle,
            text="ANSWER",
            text_normalized="answer",
            evaluation=evaluation,
        )
        guess.full_clean()
        guess.save()
        guess.refresh_from_db()

        assert guess.label == evaluation.default_label

    guess_with_custom_label = Guess(
        user=user,
        puzzle=puzzle,
        text="ANSWER",
        text_normalized="answer",
        evaluation=GuessEvaluation.INTERMEDIATE,
        label="Custom Intermediate Label",
    )
    guess_with_custom_label.full_clean()
    guess_with_custom_label.save()
    guess_with_custom_label.refresh_from_db()
    assert guess_with_custom_label.label == "Custom Intermediate Label"
