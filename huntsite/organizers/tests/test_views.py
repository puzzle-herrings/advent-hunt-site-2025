from string import ascii_uppercase

from django.urls import reverse
import pytest

from huntsite.puzzles.factories import FeederPuzzleFactory, SecretMetaPuzzleFactory
from huntsite.puzzles.models import Guess, GuessEvaluation, Solve
from huntsite.puzzles.services import guess_submit, secret_meta_unlock
from huntsite.users.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_organizer_dashboard_view(client):
    """Smoke test for the Organizer Dashboard view."""
    # Anonymous user should get 404
    response = client.get(reverse("organizer_dashboard"))
    assert response.status_code == 404

    # Regular user should get 404
    user = UserFactory()
    client.force_login(user)
    response = client.get(reverse("organizer_dashboard"))
    assert response.status_code == 404

    # User with permissions should be able to access
    organizer = UserFactory(is_organizer=True)
    client.force_login(organizer)
    response = client.get(reverse("organizer_dashboard"))
    assert response.status_code == 200


def test_organizer_solves_view_permissions(client):
    puzzle = FeederPuzzleFactory()
    solving_team = UserFactory()
    Solve.objects.create(user=solving_team, puzzle=puzzle, is_secret=False)

    response = client.get(reverse("organizer_solves"))
    assert response.status_code == 404

    client.force_login(solving_team)
    response = client.get(reverse("organizer_solves"))
    assert response.status_code == 404

    organizer = UserFactory(is_organizer=True)
    client.force_login(organizer)
    response = client.get(reverse("organizer_solves"))
    assert response.status_code == 200
    content = response.content.decode()
    assert solving_team.team_name in content
    assert puzzle.title in content


def test_organizer_guesses_view_permissions(client):
    puzzle = FeederPuzzleFactory()
    guessing_team = UserFactory()
    Guess.objects.create(
        user=guessing_team,
        puzzle=puzzle,
        text="WRONG GUESS",
        text_normalized="WRONG GUESS",
        evaluation=GuessEvaluation.INCORRECT,
        label="Incorrect",
    )

    response = client.get(reverse("organizer_guesses"))
    assert response.status_code == 404

    client.force_login(guessing_team)
    response = client.get(reverse("organizer_guesses"))
    assert response.status_code == 404

    organizer = UserFactory(is_organizer=True)
    client.force_login(organizer)
    response = client.get(reverse("organizer_guesses"))
    assert response.status_code == 200
    content = response.content.decode()
    assert guessing_team.team_name in content
    assert puzzle.title in content
    assert "WRONG GUESS" in content


def test_side_quest_dashboard_view(client):
    """Smoke test for the Side Quest Dashboard view."""

    # Set up non-trivial secret meta puzzle data
    intermediate_answers = [ascii_uppercase[i] * 3 for i in range(10)]
    secret_meta = SecretMetaPuzzleFactory(
        answer="TOP SECRET", intermediate_answers=intermediate_answers
    )

    participants = [UserFactory() for _ in range(3)]
    past_testers = [UserFactory(was_tester=True) for _ in range(3)]
    for team in participants + past_testers:
        secret_meta_unlock(team)
    for team in participants[:2] + past_testers[:2]:
        for i in range(5):
            guess_submit(secret_meta, team, f"WRONG GUESS {ascii_uppercase[i]}")
        for i in range(3):
            guess_submit(secret_meta, team, intermediate_answers[i])
    for team in participants[:1] + past_testers[:1]:
        guess_submit(secret_meta, team, secret_meta.answer)

    # Anonymous user should get 404
    response = client.get(reverse("side_quest_dashboard"))
    assert response.status_code == 404

    # Regular user should get 404
    user = UserFactory()
    client.force_login(user)
    response = client.get(reverse("side_quest_dashboard"))
    assert response.status_code == 404

    # User with permissions should be able to access
    organizer = UserFactory(is_organizer=True)
    client.force_login(organizer)
    response = client.get(reverse("side_quest_dashboard"))
    assert response.status_code == 200
