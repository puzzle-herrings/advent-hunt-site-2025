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


def test_navbar_secret_content_link(client):
    """Secret content page link in navbar appears under expected conditions."""
    puzzle = FeederPuzzleFactory(
        available_at=timezone.now() - timezone.timedelta(days=1), secret_answer="SECRET ANSWER"
    )

    response = client.get(reverse("home"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find("a", id="nav-secret-content")

    # User has not discovered any secret answers yet
    user = UserFactory()
    client.force_login(user)
    assert not user.puzzle_state.has_discovered_secrets
    response = client.get(reverse("home"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find("a", id="nav-secret-content")

    # Now the user discovers a secret answer
    guess_submit(puzzle, user, "SECRET ANSWER")
    user.puzzle_state.refresh_from_db()
    assert user.puzzle_state.has_discovered_secrets
    response = client.get(reverse("home"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    link = soup.find("a", id="nav-secret-content")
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


def test_has_discovered_secrets_toggle_status(client):
    # Anonymous user should get 404
    response = client.post(reverse("discovered_secrets_toggle_status"))
    assert response.status_code == 404

    user = UserFactory()
    client.force_login(user)
    state = user.puzzle_state
    assert not state.has_discovered_secrets

    # Regular user should 404
    response = client.get(reverse("discovered_secrets_toggle_status"))
    assert response.status_code == 404
    assert not state.has_discovered_secrets

    # Set user to tester
    user.is_tester = True
    user.save()

    # Tester should still 404
    response = client.get(reverse("discovered_secrets_toggle_status"))
    assert response.status_code == 404
    assert not state.has_discovered_secrets

    # Set user to supertester
    user.is_supertester = True
    user.save()

    response = client.post(reverse("discovered_secrets_toggle_status"))
    assert response.status_code == 200
    assert "Discovered secrets toggle state toggled to True." in response.content.decode()

    state.refresh_from_db()
    assert state.has_discovered_secrets

    response = client.post(reverse("discovered_secrets_toggle_status"))
    assert response.status_code == 200
    assert "Discovered secrets toggle state toggled to False." in response.content.decode()

    state.refresh_from_db()
    assert not state.has_discovered_secrets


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


def test_secret_meta_toggle_solved(client):
    # Anonymous user should get 404
    response = client.post(reverse("secret_meta_toggle_solved"))
    assert response.status_code == 404

    user = UserFactory()
    client.force_login(user)
    state = user.puzzle_state
    assert not state.has_secret_meta_solved

    # Regular user should 404
    response = client.get(reverse("secret_meta_toggle_solved"))
    assert response.status_code == 404
    assert not state.has_secret_meta_solved

    # Set user to tester
    user.is_tester = True
    user.save()

    # Tester should still 404
    response = client.get(reverse("secret_meta_toggle_solved"))
    assert response.status_code == 404
    assert not state.has_secret_meta_solved

    # Set user to supertester
    user.is_supertester = True
    user.save()

    response = client.post(reverse("secret_meta_toggle_solved"))
    assert response.status_code == 200
    assert "Secret meta solved state toggled to True." in response.content.decode()

    state.refresh_from_db()
    assert state.has_secret_meta_solved

    response = client.post(reverse("secret_meta_toggle_solved"))
    assert response.status_code == 200
    assert "Secret meta solved state toggled to False." in response.content.decode()

    state.refresh_from_db()
    assert not state.has_secret_meta_solved
