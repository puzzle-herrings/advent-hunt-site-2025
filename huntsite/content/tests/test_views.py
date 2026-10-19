from datetime import timedelta

from bs4 import BeautifulSoup
from django.urls import reverse
from django.utils import timezone
import pytest

from huntsite.content.factories import (
    AboutEntryFactory,
    AttributionsEntryFactory,
    StoryContentFactory,
    UpdateEntryFactory,
)
from huntsite.content.models import WrapupEntry
from huntsite.puzzles.factories import (
    FeederPuzzleFactory,
    PuzzleAttributionsEntryFactory,
    SuperMetaPuzzleFactory,
)
from huntsite.puzzles.services import guess_submit, secret_meta_mark_solved
from huntsite.users.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_home_page(client):
    response = client.get(reverse("home"))
    assert response.status_code == 200
    assert "Advent Puzzle Hunt" in response.content.decode()

    user = UserFactory()
    client.force_login(user)
    response = client.get(reverse("home"))
    assert response.status_code == 200
    assert "Advent Puzzle Hunt" in response.content.decode()


def test_home_page_story_content(client, settings):
    """Story content changes based on hunt state."""
    StoryContentFactory()

    # Prehunt
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)
    response = client.get(reverse("home"))
    assert response.status_code == 200
    assert "This is the pre-hunt story." in response.content.decode()

    # Hunt live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)
    response = client.get(reverse("home"))
    assert response.status_code == 200
    assert "This is the live story preview." in response.content.decode()


def test_home_page_splash_image(client, settings):
    """Splash image changes based on hunt state, with a plane toggle once live."""
    # Prehunt
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)
    response = client.get(reverse("home"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.select_one(".splash-mask.prehunt")
    assert soup.select_one(".splash-mask.prehunt img").get("loading") is None
    assert soup.select_one(".snowflakes.drifting")
    assert not soup.select_one(".splash-mask.live")
    assert not soup.select_one(".snowflakes.falling")
    assert not soup.select_one(".splash-toggle")

    # Hunt live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)
    response = client.get(reverse("home"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.select_one(".splash-frame .splash-mask.live.home-splash-penguins")
    assert soup.select_one(".home-splash-penguins .snowflakes.falling")
    assert soup.select_one(".splash-frame .home-splash-plane .splash-mask.prehunt")
    assert soup.select_one(".home-splash-plane .splash-mask.prehunt img")["loading"] == "lazy"
    assert soup.select_one(".home-splash-plane .snowflakes.drifting")
    buttons = soup.select(".splash-frame .splash-toggle button")
    assert [b["aria-label"] for b in buttons] == ["Penguins", "Plane"]
    assert all(b.select_one("svg") for b in buttons)

    # Hunt ended
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=3)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)
    response = client.get(reverse("home"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.select_one(".splash-frame .splash-mask.live.home-splash-penguins")
    assert soup.select_one(".home-splash-penguins .snowflakes.falling")
    assert soup.select_one(".splash-frame .home-splash-plane .splash-mask.prehunt")
    assert soup.select_one(".home-splash-plane .splash-mask.prehunt img")["loading"] == "lazy"
    assert soup.select_one(".home-splash-plane .snowflakes.drifting")
    buttons = soup.select(".splash-frame .splash-toggle button")
    assert [b["aria-label"] for b in buttons] == ["Penguins", "Plane"]
    assert all(b.select_one("svg") for b in buttons)


def test_about_page(client):
    AboutEntryFactory(
        title="But do you recall the most famous reindeer of all?",
        content="Rudolph the red-nosed reindeer had a very shiny nose.",
    )
    AboutEntryFactory(
        title="Won't you guide my sleigh tonight?",
        content="Rudolph the Red-Nosed Reindeer, you'll go down in history.",
    )

    response = client.get(reverse("about"))
    assert response.status_code == 200
    assert b"But do you recall" in response.content
    assert b"had a very shiny nose" in response.content
    assert b"guide my sleigh tonight" in response.content
    assert b"go down in history" in response.content


def test_about_page_sidebar_image(client, settings):
    """Sidebar image should only appear on about page after hunt state is live."""
    # Prehunt, no sidebar image
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)
    response = client.get(reverse("about"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find("picture", class_="sidebar-image") is None

    # Hunt live, sidebar image appears
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)
    response = client.get(reverse("about"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find("picture", class_="sidebar-image") is not None

    # Hunt ended, sidebar image still there
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=3)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)
    response = client.get(reverse("about"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find("picture", class_="sidebar-image") is not None


def test_attributions_page(client, settings):
    # By default, attributions page is disabled
    response = client.get(reverse("attributions"))
    assert response.status_code == 404

    # Enable attributions page
    settings.ATTRIBUTIONS_PAGE_ENABLED = True

    attrs_entry = AttributionsEntryFactory()
    puzz_attrs_entry1 = PuzzleAttributionsEntryFactory(
        puzzle=FeederPuzzleFactory(available_at=timezone.now() - timedelta(days=2))
    )
    puzz_attrs_entry2 = PuzzleAttributionsEntryFactory(
        puzzle=FeederPuzzleFactory(available_at=timezone.now() - timedelta(days=1))
    )
    puzz_attrs_entry3 = PuzzleAttributionsEntryFactory(
        puzzle=FeederPuzzleFactory(available_at=timezone.now() + timedelta(days=1))
    )
    puzz_attrs_entry4 = PuzzleAttributionsEntryFactory(
        puzzle=FeederPuzzleFactory(available_at=timezone.now() + timedelta(days=2))
    )
    extra_puzz = FeederPuzzleFactory()

    response = client.get(reverse("attributions"))
    assert response.status_code == 200
    assert attrs_entry.title in response.content.decode()
    assert puzz_attrs_entry1.puzzle.title in response.content.decode()
    assert puzz_attrs_entry2.puzzle.title in response.content.decode()
    assert puzz_attrs_entry3.puzzle.title not in response.content.decode()
    assert puzz_attrs_entry4.puzzle.title not in response.content.decode()
    assert extra_puzz.title not in response.content.decode()


def test_updates_page(client):
    UpdateEntryFactory(
        content="The North Pole is a-buzz with activity as elves prepare for the big day.",
        published_at=timezone.now() - timedelta(days=1),
    )
    UpdateEntryFactory(
        content="The reindeer are practicing their take-offs and landings.",
        published_at=timezone.now() - timedelta(days=3),
    )
    UpdateEntryFactory(
        content="Santa is checking his list twice.",
        published_at=timezone.now() - timedelta(days=2),
    )

    response = client.get(reverse("updates"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    entries = soup.find_all("div", class_="update-entry")
    assert len(entries) == 3
    assert "North Pole" in entries[0].text
    assert "Santa" in entries[1].text
    assert "reindeer" in entries[2].text


@pytest.mark.django_db(transaction=True)
def test_updates_navbar(client):
    # No update entries - no navbar link
    response = client.get(reverse("home"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="navbar-updates")

    # Create an update entry - navbar link should appear
    UpdateEntryFactory(
        content="The elves are busy wrapping presents.",
        published_at=timezone.now() - timedelta(days=1),
    )
    response = client.get(reverse("home"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(id="navbar-updates")


def test_victory_page(client, settings):
    # Hunt is live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timedelta(days=3)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timedelta(days=3)

    # Redirects to login for anonymous users
    response = client.get(reverse("victory"))
    assert response.status_code == 302

    # 404 until supermeta is solved
    team = UserFactory()
    client.force_login(team)
    response = client.get(reverse("victory"))
    assert response.status_code == 404

    # Solve supermeta
    supermeta = SuperMetaPuzzleFactory()
    guess_submit(supermeta, team, supermeta.answer)

    response = client.get(reverse("victory"))
    assert response.status_code == 200
    assert "Congratulations" in response.content.decode()

    # Organizer can see automatically
    organizer = UserFactory(is_organizer=True)
    client.force_login(organizer)
    response = client.get(reverse("victory"))
    assert response.status_code == 200
    assert "Congratulations" in response.content.decode()


def test_victory_page_hunt_ended(client, settings):
    ## Hunt is ended
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timedelta(days=5)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timedelta(days=1)

    # Everyone can view victory page after hunt ended
    response = client.get(reverse("victory"))
    assert response.status_code == 200
    assert "Congratulations" in response.content.decode()

    team = UserFactory()
    client.force_login(team)
    response = client.get(reverse("victory"))
    assert response.status_code == 200
    assert "Congratulations" in response.content.decode()


def test_secret_victory_page(client, settings):
    # Hunt is live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timedelta(days=3)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timedelta(days=3)

    # Redirects to login for anonymous users
    response = client.get(reverse("secret_victory"))
    assert response.status_code == 302

    # 404 until supermeta secret is solved
    team = UserFactory()
    client.force_login(team)
    response = client.get(reverse("secret_victory"))
    assert response.status_code == 404

    # Solve supermeta secret
    supermeta = SuperMetaPuzzleFactory(secret_answer="SUPER SECRET ANSWER")
    secret_meta_mark_solved(team)
    guess_submit(supermeta, team, supermeta.secret_answer)

    response = client.get(reverse("secret_victory"))
    assert response.status_code == 200
    assert "Secret Ending" in response.content.decode()

    # Organizer can see automatically
    organizer = UserFactory(is_organizer=True)
    client.force_login(organizer)
    response = client.get(reverse("secret_victory"))
    assert response.status_code == 200
    assert "Secret Ending" in response.content.decode()


def test_secret_victory_page_hunt_ended(client, settings):
    ## Hunt is ended
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timedelta(days=5)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timedelta(days=1)

    # Everyone can view secret victory page after hunt ended
    response = client.get(reverse("secret_victory"))
    assert response.status_code == 200
    assert "Secret Ending" in response.content.decode()

    team = UserFactory()
    client.force_login(team)
    response = client.get(reverse("secret_victory"))
    assert response.status_code == 200
    assert "Secret Ending" in response.content.decode()


def test_secret_template_rendering(client):
    """Victory template should render correct victory content."""
    organizer = UserFactory(is_organizer=True)
    client.force_login(organizer)

    StoryContentFactory(
        victory_story="This is the victory content.",
        secret_victory_story="This is the secret victory content.",
    )

    # Check victory page
    response = client.get(reverse("victory"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    # Victory content present
    assert "Victory" in soup.find("title").text
    assert "This is the victory content." in response.content.decode()
    assert soup.find(id="victory-art") is not None
    assert "completed the Advent Puzzle Hunt 2025" in response.content.decode()
    # Secret victory content absent
    assert "Secret Ending" not in soup.find("title").text
    assert "This is the secret victory content." not in response.content.decode()
    assert soup.find(id="secret-victory-art") is None
    assert "found the secret ending" not in response.content.decode()

    # Check secret victory page
    response = client.get(reverse("secret_victory"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    # Victory content absent
    assert "Victory" not in soup.find("title").text
    assert "This is the victory content." not in response.content.decode()
    assert soup.find(id="victory-art") is None
    assert "completed the Advent Puzzle Hunt 2025" not in response.content.decode()
    # Secret victory content present
    assert "Secret Ending" in soup.find("title").text
    assert "This is the secret victory content." in response.content.decode()
    assert soup.find(id="secret-victory-art") is not None
    assert "found the secret ending" in response.content.decode()


def test_wrapup_navbar(client, settings):
    ## Hunt state is live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timedelta(days=3)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timedelta(days=3)

    wrapup_entry = WrapupEntry.get_solo()
    wrapup_entry.content = "Merry Christmas to all, and to all a good night!"
    wrapup_entry.available_at = timezone.now() + timedelta(days=6)
    wrapup_entry.save()

    response = client.get(reverse("home"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find("a", class_="navbar-item", string="Wrap-up")

    ## Hint state is ended but before wrapup available
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timedelta(days=2)
    response = client.get(reverse("home"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find("a", class_="navbar-item", string="Wrap-up")

    ## Wrapup is available
    wrapup_entry.available_at = timezone.now() - timedelta(days=1)
    wrapup_entry.save()
    response = client.get(reverse("home"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find("a", class_="navbar-item", string="Wrap-up")


def test_wrapup_page(client):
    wrapup_entry = WrapupEntry.get_solo()
    wrapup_entry.content = "Merry Christmas to all, and to all a good night!"
    wrapup_entry.save()

    # 404 on wrapup page if not available
    response = client.get(reverse("wrapup"))
    assert response.status_code == 404

    # Update wrapup entry to be available
    wrapup_entry.available_at = timezone.now() - timedelta(days=1)
    wrapup_entry.save()
    response = client.get(reverse("wrapup"))
    assert response.status_code == 200
    assert wrapup_entry.content in response.content.decode()
