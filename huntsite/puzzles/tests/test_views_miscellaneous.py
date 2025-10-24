from bs4 import BeautifulSoup
from django.urls import reverse
from django.utils import timezone
import pytest

from huntsite.puzzles.factories import (
    FeederPuzzleFactory,
)
from huntsite.puzzles.services import (
    guess_submit,
)
from huntsite.users.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_navbar_secret_leaderboard_link(client):
    """Secret leaderboard link in navbar appears under expected conditions."""
    puzzle = FeederPuzzleFactory(
        available_at=timezone.now() - timezone.timedelta(days=1), secret_answer="SECRET ANSWER"
    )

    response = client.get(reverse("home"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find("a", id="nav-secret-leaderboard")

    # User has not discovered any secret answers yet
    user = UserFactory()
    client.force_login(user)
    assert not user.puzzle_state.has_discovered_secrets
    response = client.get(reverse("home"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find("a", id="nav-secret-leaderboard")

    # Now the user discovers a secret answer
    guess_submit(puzzle, user, "SECRET ANSWER")
    user.puzzle_state.refresh_from_db()
    assert user.puzzle_state.has_discovered_secrets
    response = client.get(reverse("home"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    link = soup.find("a", id="nav-secret-leaderboard")
    assert link


def test_supermeta_toggle_unlock(client):
    """Test that supermeta toggle unlock view works correctly."""
    # Anonymous user should get 404
    response = client.post(reverse("supermeta_toggle_unlock"))
    assert response.status_code == 404

    user = UserFactory()
    client.force_login(user)
    state = user.puzzle_state
    assert not state.has_supermeta_unlocked

    # Regular user should 404
    response = client.get(reverse("supermeta_toggle_unlock"))
    assert response.status_code == 404
    assert not state.has_supermeta_unlocked

    # Set user to tester
    user.is_tester = True
    user.save()

    # Tester should still 404
    response = client.get(reverse("supermeta_toggle_unlock"))
    assert response.status_code == 404
    assert not state.has_supermeta_unlocked

    # Set user to supertester
    user.is_supertester = True
    user.save()

    # Now toggle should succeed
    response = client.post(reverse("supermeta_toggle_unlock"))
    assert response.status_code == 200
    assert "Supermeta unlock state toggled to True." in response.content.decode()

    state.refresh_from_db()
    assert state.has_supermeta_unlocked

    response = client.post(reverse("supermeta_toggle_unlock"))
    assert response.status_code == 200
    assert "Supermeta unlock state toggled to False." in response.content.decode()

    state.refresh_from_db()
    assert not state.has_supermeta_unlocked


def test_secret_meta_toggle_unlock(client):
    # Anonymous user should get 404
    response = client.post(reverse("secret_meta_toggle_unlock"))
    assert response.status_code == 404

    user = UserFactory()
    client.force_login(user)
    state = user.puzzle_state
    assert not state.has_secret_meta_unlocked

    # Regular user should 404
    response = client.get(reverse("secret_meta_toggle_unlock"))
    assert response.status_code == 404
    assert not state.has_secret_meta_unlocked

    # Set user to tester
    user.is_tester = True
    user.save()

    # Tester should still 404
    response = client.get(reverse("secret_meta_toggle_unlock"))
    assert response.status_code == 404
    assert not state.has_secret_meta_unlocked

    # Set user to supertester
    user.is_supertester = True
    user.save()

    response = client.post(reverse("secret_meta_toggle_unlock"))
    assert response.status_code == 200
    assert "Secret meta unlock state toggled to True." in response.content.decode()

    state.refresh_from_db()
    assert state.has_secret_meta_unlocked

    response = client.post(reverse("secret_meta_toggle_unlock"))
    assert response.status_code == 200
    assert "Secret meta unlock state toggled to False." in response.content.decode()

    state.refresh_from_db()
    assert not state.has_secret_meta_unlocked
