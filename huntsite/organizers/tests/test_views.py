from django.urls import reverse
import pytest

from huntsite.puzzles.factories import FeederPuzzleFactory
from huntsite.puzzles.models import Guess, GuessEvaluation, Solve
from huntsite.users.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_organizer_dashboard_view(client):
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
