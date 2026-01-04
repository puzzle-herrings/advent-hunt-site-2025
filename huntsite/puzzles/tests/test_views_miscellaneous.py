from bs4 import BeautifulSoup
from django.urls import reverse
from django.utils import timezone
import pytest

from huntsite.puzzles.factories import (
    FeederPuzzleFactory,
    MetaPuzzleFactory,
    SecretMetaPuzzleFactory,
    SuperMetaPuzzleFactory,
)
from huntsite.puzzles.services import (
    guess_submit,
    secret_meta_unlock,
    secrets_mark_discovered,
    supermeta_mark_solved,
    supermeta_secret_mark_solved,
    supermeta_unlock,
)
from huntsite.users.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_navbar_secret_content_link(client, settings):
    """Secret content page link in navbar appears under expected conditions."""
    puzzle = FeederPuzzleFactory(
        available_at=timezone.now() - timezone.timedelta(days=1), secret_answer="SECRET ANSWER"
    )

    # Hunt is live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=1)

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


def test_navbar_secret_content_link_hunt_ended(client, settings):
    """Secret content page link in navbar appears after hunt ended."""
    # Hunt is ended
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    response = client.get(reverse("home"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    link = soup.find("a", id="nav-secret-content")
    assert link

    # User who is logged in should also see it
    user = UserFactory()
    client.force_login(user)
    response = client.get(reverse("home"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    link = soup.find("a", id="nav-secret-content")
    assert link


def test_supermeta_unlocked_notification_view(client):
    """Test that supermeta unlocked notification view works correctly."""
    supermeta = SuperMetaPuzzleFactory()

    # Anonymous user should get 302 to login page
    response = client.get(reverse("notification_supermeta_unlocked"))
    assert response.status_code == 302

    user = UserFactory()
    client.force_login(user)

    # Regular user should get 204
    response = client.get(reverse("notification_supermeta_unlocked"))
    assert response.status_code == 204
    assert supermeta.title not in response.content.decode()
    assert supermeta.get_absolute_url() not in response.content.decode()

    # Now they unlock the supermeta
    supermeta_unlock(user)

    response = client.get(reverse("notification_supermeta_unlocked"))
    assert response.status_code == 200
    assert supermeta.title in response.content.decode()
    assert supermeta.get_absolute_url() in response.content.decode()


def test_secret_meta_unlocked_notification_view(client):
    """Test that secret meta unlocked notification view works correctly."""
    secret_meta = SecretMetaPuzzleFactory()

    # Anonymous user should get 302 to login page
    response = client.get(reverse("notification_secret_meta_unlocked"))
    assert response.status_code == 302

    user = UserFactory()
    client.force_login(user)

    # Regular user should get 204
    response = client.get(reverse("notification_secret_meta_unlocked"))
    assert response.status_code == 204
    assert secret_meta.title not in response.content.decode()
    assert secret_meta.get_absolute_url() not in response.content.decode()

    # Now they unlock the secret meta
    secret_meta_unlock(user)

    response = client.get(reverse("notification_secret_meta_unlocked"))
    assert response.status_code == 200
    assert secret_meta.title in response.content.decode()
    assert secret_meta.get_absolute_url() in response.content.decode()


def test_puzzle_state_notifications(client):
    """Puzzle state notifications should not reveal unauthorized info."""
    FeederPuzzleFactory()
    MetaPuzzleFactory()
    SuperMetaPuzzleFactory()
    SecretMetaPuzzleFactory()

    # Anonymous user
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find("div", id="notification-discovered-secrets")
    assert not soup.find("div", id="notification-loading-supermeta-unlocked")
    assert not soup.find("div", id="notification-supermeta-unlocked")
    assert not soup.find("div", id="notification-loading-secret-meta-unlocked")
    assert not soup.find("div", id="notification-secret-meta-unlocked")
    assert not soup.find("div", id="notification-supermeta-solved")
    assert not soup.find("div", id="notification-supermeta-secret-solved")

    # Regular user
    user = UserFactory()
    client.force_login(user)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find("div", id="notification-discovered-secrets")
    assert not soup.find("div", id="notification-loading-supermeta-unlocked")
    assert not soup.find("div", id="notification-supermeta-unlocked")
    assert not soup.find("div", id="notification-loading-secret-meta-unlocked")
    assert not soup.find("div", id="notification-secret-meta-unlocked")
    assert not soup.find("div", id="notification-supermeta-solved")
    assert not soup.find("div", id="notification-supermeta-secret-solved")

    # Now unlock discovered secrets
    secrets_mark_discovered(user)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find("div", id="notification-discovered-secrets")
    assert not soup.find("div", id="notification-loading-supermeta-unlocked")
    assert not soup.find("div", id="notification-supermeta-unlocked")
    assert not soup.find("div", id="notification-loading-secret-meta-unlocked")
    assert not soup.find("div", id="notification-secret-meta-unlocked")
    assert not soup.find("div", id="notification-supermeta-solved")
    assert not soup.find("div", id="notification-supermeta-secret-solved")

    # Now also unlock secret meta
    secret_meta_unlock(user)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find("div", id="notification-discovered-secrets")
    assert not soup.find("div", id="notification-loading-supermeta-unlocked")
    assert not soup.find("div", id="notification-supermeta-unlocked")
    assert soup.find("div", id="notification-loading-secret-meta-unlocked")
    assert not soup.find("div", id="notification-supermeta-solved")
    assert not soup.find("div", id="notification-supermeta-secret-solved")

    # Now unlock supermeta
    supermeta_unlock(user)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find("div", id="notification-discovered-secrets")
    assert soup.find("div", id="notification-loading-supermeta-unlocked")
    assert soup.find("div", id="notification-loading-secret-meta-unlocked")
    assert not soup.find("div", id="notification-supermeta-solved")
    assert not soup.find("div", id="notification-supermeta-secret-solved")

    # Now solve supermeta
    supermeta_mark_solved(user)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find("div", id="notification-discovered-secrets")
    assert soup.find("div", id="notification-loading-supermeta-unlocked")
    assert soup.find("div", id="notification-loading-secret-meta-unlocked")
    assert soup.find("div", id="notification-supermeta-solved")
    assert not soup.find("div", id="notification-supermeta-secret-solved")

    # Now solve supermeta secret answer
    supermeta_secret_mark_solved(user)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find("div", id="notification-discovered-secrets")
    assert soup.find("div", id="notification-loading-supermeta-unlocked")
    assert soup.find("div", id="notification-loading-secret-meta-unlocked")
    assert soup.find("div", id="notification-supermeta-solved")
    assert soup.find("div", id="notification-supermeta-secret-solved")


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
