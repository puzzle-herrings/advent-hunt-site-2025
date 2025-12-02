import string

from django.contrib.auth.models import AnonymousUser
from django.utils import timezone
import pytest

from huntsite.puzzles.factories import (
    FeederPuzzleFactory,
    MetaPuzzleFactory,
    SecretMetaPuzzleFactory,
    SuperMetaPuzzleFactory,
)
from huntsite.puzzles.models import (
    Guess,
    GuessEvaluation,
    IntermediateAnswer,
    Puzzle,
)
from huntsite.puzzles.services import guess_submit, secret_meta_unlock, supermeta_unlock
from huntsite.users.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_puzzle_queryset_with_user_solves():
    """Custom queryset method with_user_solves annotates returned queryset with is_solved."""
    puzzle = FeederPuzzleFactory()
    user = UserFactory()

    result_without = Puzzle.objects.first()
    assert not hasattr(result_without, "is_solved")

    result_with = Puzzle.objects.with_user_solves(user).first()
    assert hasattr(result_with, "is_solved")
    assert not result_with.is_solved

    guess_submit(puzzle, user, puzzle.answer)
    result_with_after_solve = Puzzle.objects.with_user_solves(user).first()
    assert hasattr(result_with_after_solve, "is_solved")
    assert result_with_after_solve.is_solved

    # Anonmymous user should not have any solves
    anon_user = AnonymousUser()
    result_with_anon = Puzzle.objects.with_user_solves(anon_user).first()
    assert hasattr(result_with_anon, "is_solved")
    assert not result_with_anon.is_solved


def test_puzzle_queryset_with_user_solves_secret_answer():
    """Custom queryset method with_user_solves annotates returned queryset with is_secret_solved
    for secret answers."""
    puzzle = FeederPuzzleFactory(secret_answer="SUPER SECRET")
    user = UserFactory()

    result_without = Puzzle.objects.first()
    assert not hasattr(result_without, "is_secret_solved")

    result_with = Puzzle.objects.with_user_solves(user).first()
    assert hasattr(result_with, "is_secret_solved")
    assert not result_with.is_secret_solved

    guess_submit(puzzle, user, puzzle.secret_answer)
    result_with_after_secret_solve = Puzzle.objects.with_user_solves(user).first()
    assert hasattr(result_with_after_secret_solve, "is_secret_solved")
    assert result_with_after_secret_solve.is_secret_solved
    assert hasattr(result_with_after_secret_solve, "is_solved")
    assert not result_with_after_secret_solve.is_solved

    guess_submit(puzzle, user, puzzle.answer)
    guess_submit(puzzle, user, puzzle.secret_answer)
    result_with_after_both_solves = Puzzle.objects.with_user_solves(user).first()
    assert hasattr(result_with_after_both_solves, "is_secret_solved")
    assert result_with_after_both_solves.is_secret_solved
    assert hasattr(result_with_after_both_solves, "is_solved")
    assert result_with_after_both_solves.is_solved

    # Anonymous user should not have any solves
    anon_user = AnonymousUser()
    result_with_anon = Puzzle.objects.with_user_solves(anon_user).first()
    assert hasattr(result_with_anon, "is_secret_solved")
    assert not result_with_anon.is_secret_solved
    assert hasattr(result_with_anon, "is_solved")
    assert not result_with_anon.is_solved


def test_puzzle_manager_with_solve_stats():
    users = [UserFactory() for _ in range(5)]
    tester = UserFactory(is_tester=True)  # Should not count toward solves

    puzzle1 = FeederPuzzleFactory()
    for user in users[0:3]:
        guess_submit(puzzle1, user, puzzle1.answer)
    guess_submit(puzzle1, tester, puzzle1.answer)

    result = Puzzle.objects.with_solve_stats().get(pk=puzzle1.pk)
    assert result.num_solves == 3
    assert result.num_secret_solves == 0
    assert result.num_any_solves == 3

    puzzle2 = FeederPuzzleFactory(secret_answer="SECRET ANSWER")
    for user in users[0:2]:  # two users
        guess_submit(puzzle2, user, puzzle2.answer)
    for user in users[1:4]:  # three users, one overlap
        guess_submit(puzzle2, user, puzzle2.secret_answer)
    guess_submit(puzzle2, tester, puzzle2.answer)
    guess_submit(puzzle2, tester, puzzle2.secret_answer)

    result = Puzzle.objects.with_solve_stats().get(pk=puzzle2.pk)
    assert result.num_solves == 2
    assert result.num_secret_solves == 3
    assert result.num_any_solves == 4  # 2 + 3 - 1 overlap


def test_puzzle_manager_with_guess_stats():
    intermediate_answer = "KEEP GOING ANSWER"
    puzzle = FeederPuzzleFactory(answer="THE ANSWER", intermediate_answers=[intermediate_answer])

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


def test_puzzle_filter_visible_for_prehunt(settings):
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)

    _ = [
        FeederPuzzleFactory(
            title=f"Feeder {i}",
            available_at=timezone.now() + timezone.timedelta(days=i + 1),
        )
        for i in range(5)
    ]
    _ = [MetaPuzzleFactory(title=f"Meta {i}", meta_index=i + 1) for i in range(4)]
    _ = SecretMetaPuzzleFactory(title="Secret Meta")
    _ = SuperMetaPuzzleFactory(title="Supermeta")

    anonymous_user = AnonymousUser()
    results = Puzzle.objects.filter_visible_for(anonymous_user, as_of=timezone.now())
    assert len(results) == 0

    user = UserFactory()
    results = Puzzle.objects.filter_visible_for(user, as_of=timezone.now())
    assert len(results) == 0


def test_puzzle_filter_visible_for_hunt_live(settings):
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=1)

    N = 3
    past_feeders = [
        FeederPuzzleFactory(
            title=f"Feeder Past {i}", available_at=timezone.now() + timezone.timedelta(days=-N + i)
        )
        for i in range(N)
    ]
    _ = [
        FeederPuzzleFactory(
            title=f"Feeder Future {i}",
            available_at=timezone.now() + timezone.timedelta(days=N + i),
        )
        for i in range(N)
    ]
    metas = [MetaPuzzleFactory(title=f"Meta {i}", meta_index=i + 1) for i in range(4)]
    secret_meta = SecretMetaPuzzleFactory(title="Secret Meta")
    supermeta = SuperMetaPuzzleFactory(title="Supermeta")

    anonymous_user = AnonymousUser()
    results = Puzzle.objects.filter_visible_for(anonymous_user, as_of=timezone.now())
    assert set(results) == set(past_feeders + metas)

    user = UserFactory()
    # No unlocks
    results = Puzzle.objects.filter_visible_for(user, as_of=timezone.now())
    assert set(results) == set(past_feeders + metas)
    # Unlock supermeta
    supermeta_unlock(user)
    user.refresh_from_db()
    results = Puzzle.objects.filter_visible_for(user, as_of=timezone.now())
    assert set(results) == set(past_feeders + metas + [supermeta])
    # Unlock secret meta
    secret_meta_unlock(user)
    user.refresh_from_db()
    results = Puzzle.objects.filter_visible_for(user, as_of=timezone.now())
    assert set(results) == set(past_feeders + metas + [supermeta] + [secret_meta])


def test_intermediate_answer_create():
    """Creating an intermediate answer should normalize the answer."""
    puzzle = FeederPuzzleFactory()
    intermediate_answer = IntermediateAnswer(
        puzzle=puzzle,
        answer="INTERMEDIATE ANSWER",
    )
    intermediate_answer.full_clean()
    intermediate_answer.save()
    intermediate_answer.refresh_from_db()
    assert intermediate_answer.answer_normalized == "INTERMEDIATEANSWER"


def test_puzzle_solve_stats_and_guess_stats():
    puzzle1 = FeederPuzzleFactory()
    puzzle2 = FeederPuzzleFactory()
    puzzle3 = FeederPuzzleFactory()

    users = [UserFactory() for _ in range(10)]
    admin = UserFactory(is_staff=True)
    tester = UserFactory(is_tester=True)
    organizer = UserFactory(is_organizer=True)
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
    for user in (admin, tester, organizer, inactive):
        guess_submit(puzzle3, user, puzzle3.answer + "WRONG")
        guess_submit(puzzle3, user, puzzle3.answer)

    puzzles = Puzzle.objects.with_solve_stats().with_guess_stats().order_by("id").all()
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
    puzzle = FeederPuzzleFactory(answer="ANSWER")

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
