from pathlib import PurePosixPath

from bs4 import BeautifulSoup
from django.contrib.messages import get_messages
from django.test import Client
from django.urls import reverse
from django.utils import timezone
import pytest

from huntsite.core.sessions import (
    TIME_TRAVEL_SESSION_VAR,
    get_time_travel_at,
)
from huntsite.puzzles.factories import FeederPuzzleFactory
from huntsite.users.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_favicon_redirect(client):
    response = client.get(reverse("favicon_redirect"))
    assert response.status_code == 302

    redirect_filename = PurePosixPath(response["Location"]).name
    assert redirect_filename.startswith("favicon")
    assert redirect_filename.endswith(".ico")
    assert response["Cache-Control"] == "public, max-age=86400"

    # Redirected response should be 200
    response = client.get(response["Location"])
    assert response.status_code == 200


def test_navbar(client):
    response = client.get("/")
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    navbar = soup.find("nav")
    assert "Advent Hunt" in navbar.text
    assert "Login" in navbar.text
    assert "Register" in navbar.text

    user = UserFactory(team_name="Test Herrings 🎏")
    client.force_login(user)
    response = client.get("/")
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    navbar = soup.find("nav")
    assert "Advent Hunt" in navbar.text
    assert "Test Herrings 🎏" in navbar.text
    assert "Logout" in navbar.text


def test_navbar_hunt_ended(client, settings):
    """Navbar should not have any account-related options if hunt is ended."""
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    response = client.get("/")
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    navbar = soup.find("nav")
    assert "Advent Hunt" in navbar.text
    assert "Login" not in navbar.text
    assert "Register" not in navbar.text

    user = UserFactory(team_name="Test Herrings 🎏")
    client.force_login(user)
    response = client.get("/")
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    navbar = soup.find("nav")
    assert "Advent Hunt" in navbar.text
    assert "Test Herrings 🎏" not in navbar.text
    # Logout should be okay
    assert "Logout" in navbar.text


def test_tester_controls_in_views(client):
    """Tester controls should only appear for a user with the is_tester flag set."""
    puzzle = FeederPuzzleFactory()

    # Anonymous user
    for url in (reverse("home"), reverse("puzzle_list")):
        response = client.get(url)
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        assert not soup.find("div", class_="tester-controls-container")

    # Regular user
    user = UserFactory()
    client.force_login(user)
    for url in (reverse("home"), reverse("puzzle_list"), puzzle.get_absolute_url()):
        response = client.get(url)
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        assert not soup.find("div", class_="tester-controls-container")

    # Test user
    tester = UserFactory(is_tester=True)
    client.force_login(tester)
    for url in (reverse("home"), reverse("puzzle_list"), puzzle.get_absolute_url()):
        response = client.get(url)
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        tester_controls_div = soup.find("div", class_="tester-controls-container")
        assert tester_controls_div
        # Hunt state appears in tester controls for test user
        assert response.context["hunt_state"].name.upper() in tester_controls_div.text


def test_time_travel_set_view(client):
    user = UserFactory(is_tester=True)
    client.force_login(user)

    puzzle = FeederPuzzleFactory(
        title="Future Puzzle", available_at=timezone.now() + timezone.timedelta(days=1)
    )

    # Puzzle is not available yet
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    assert puzzle.title not in response.content.decode()

    # Time travel to the future
    time_travel_to = (timezone.now() + timezone.timedelta(days=2)).replace(second=0, microsecond=0)
    response = client.post(
        reverse("time_travel_set"),
        {
            "date": time_travel_to.strftime("%Y-%m-%d"),
            "time": time_travel_to.strftime("%H:%M"),
        },
    )
    assert response.status_code == 200
    assert response["HX-Refresh"] == "true"
    messages = list(get_messages(response.wsgi_request))
    assert len(messages) == 1
    assert str(messages[0]) == "Time travel successful."
    assert client.session[TIME_TRAVEL_SESSION_VAR] == time_travel_to.isoformat(timespec="seconds")

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    assert get_time_travel_at(response.wsgi_request.session) == time_travel_to
    assert puzzle.title in response.content.decode()


def test_announcement_message(client, settings):
    settings.ANNOUNCEMENT_MESSAGE = None
    assert settings.ANNOUNCEMENT_MESSAGE is None

    message = "This is an announcement message."

    response = client.get(reverse("home"))
    assert response.status_code == 200
    assert not response.context.get("ANNOUNCEMENT_MESSAGE")
    assert message not in response.content.decode()

    settings.ANNOUNCEMENT_MESSAGE = message
    response = client.get(reverse("home"))
    assert response.status_code == 200
    assert response.context.get("ANNOUNCEMENT_MESSAGE") == message
    assert message in response.content.decode()


def test_discord_server_link(settings):
    settings.DISCORD_SERVER_LINK = None
    assert settings.DISCORD_SERVER_LINK is None

    # Set up users
    anon_client = Client()
    user1 = UserFactory()
    user1_client = Client()
    user1_client.force_login(user1)

    # No discord server link, neither in context nor in navbar
    for user in (anon_client, user1_client):
        response = user.get(reverse("home"))
        assert response.status_code == 200
        assert not response.context.get("DISCORD_SERVER_LINK")
        soup = BeautifulSoup(response.content, "html.parser")
        assert not soup.find("a", attrs={"id": "navbar-discord"})

    # Set discord server link
    settings.DISCORD_SERVER_LINK = "https://example.com/discord"

    # Anon user still does not see, but it's in context
    response = anon_client.get(reverse("home"))
    assert response.status_code == 200
    assert response.context.get("DISCORD_SERVER_LINK")
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find("a", attrs={"id": "navbar-discord"})

    # Logged in user sees
    response = user1_client.get(reverse("home"))
    assert response.status_code == 200
    assert response.context.get("DISCORD_SERVER_LINK")
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find("a", attrs={"id": "navbar-discord"})


def test_post_hunt_survey_redirect(client, settings):
    settings.POST_HUNT_SURVEY_URL = "https://example.com/survey"

    # Anonymous user should be redirected to login
    response = client.get(reverse("post_hunt_survey_redirect"))
    assert response.status_code == 302
    assert response["Location"].startswith(reverse("account_login"))

    # Logged in user should be redirected to survey URL
    user = UserFactory()
    client.force_login(user)
    response = client.get(reverse("post_hunt_survey_redirect"))
    assert response.status_code == 302
    assert response["Location"] == settings.POST_HUNT_SURVEY_URL

    # If no survey URL is set, should return 404
    settings.POST_HUNT_SURVEY_URL = None
    response = client.get(reverse("post_hunt_survey_redirect"))
    assert response.status_code == 404


def test_bravo_nominations_redirect(client, settings):
    settings.BRAVO_NOMINATIONS_LINK = "https://example.com/bravo"

    # Anonymous user should be redirected to login
    response = client.get(reverse("bravo_nominations_redirect"))
    assert response.status_code == 302
    assert response["Location"].startswith(reverse("account_login"))

    # Logged in user should be redirected to bravo nomination link
    user = UserFactory()
    client.force_login(user)
    response = client.get(reverse("bravo_nominations_redirect"))
    assert response.status_code == 302
    assert response["Location"] == settings.BRAVO_NOMINATIONS_LINK

    # If no bravo nomination link is set, should return 404
    settings.BRAVO_NOMINATIONS_LINK = None
    response = client.get(reverse("bravo_nominations_redirect"))
    assert response.status_code == 404
