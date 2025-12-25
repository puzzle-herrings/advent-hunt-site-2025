import re
from string import ascii_uppercase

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
    supermeta_unlock,
)
from huntsite.users.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_puzzle_list_view_list_table_hunt_state(client, settings):
    """Puzzle list view displays no puzzles in calendar or list table before hunt is live."""
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=30)

    _ = [
        FeederPuzzleFactory(
            title=f"Feeder Puzzle {i + 1}",
            calendar_day=i + 1,
            available_at=timezone.now() + timezone.timedelta(days=i + 1),
        )
        for i in range(4)
    ]

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")

    # List table should not exist
    assert not soup.find("table", id="puzzle-list")

    # Now hunt is live, table should be there
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find("table", id="puzzle-list")


def test_puzzle_list_view_feeders(client, settings):
    """Puzzle list view displays only available feeders in calendar and in list table based on
    available_at date."""

    puzzles = {
        i: FeederPuzzleFactory(
            calendar_day=i,
            available_at=timezone.now() + timezone.timedelta(days=i - 3.5),
        )
        for i in range(1, 4 + 1)
    }

    settings.HUNT_IS_LIVE_DATETIME = puzzles[1].available_at

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    puzzle_list_table = soup.find("table", id="puzzle-list")

    # Only puzzles 1, 2, 3 should be displayed in calendar and table
    for i in (1, 2, 3):
        calendar_cell = soup.find(id=f"calendar-cell-feeder-{i}")
        assert "available" in calendar_cell.find("div").attrs.get("class")
        assert puzzles[i].title in calendar_cell.text
        assert puzzles[i].title in puzzle_list_table.text

    # Puzzle 4 should not be displayed in calendar and table
    calendar_cell = soup.find("div", id="calendar-cell-feeder-4")
    assert "unavailable" in calendar_cell.find("div").attrs.get("class")
    assert puzzles[4].title not in calendar_cell.text
    assert puzzles[4].title not in puzzle_list_table.text


def test_puzzle_list_view_metas(client, settings):
    metapuzzles = {i: MetaPuzzleFactory(meta_index=i) for i in range(1, 4 + 1)}

    # Prehunt: no metapuzzles should be displayed in calendar; no list table
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")

    # No metapuzzles should be displayed in calendar
    for i in (1, 2, 3, 4):
        calendar_cell = soup.find(id=f"calendar-cell-meta-{i}")
        assert "unavailable" in calendar_cell.find("div").attrs.get("class")
        assert metapuzzles[i].title not in calendar_cell.text

    # Hunt live: all metapuzzles should be displayed in calendar and list table
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    puzzle_list_table = soup.find("table", id="puzzle-list")

    for i in (1, 2, 3, 4):
        calendar_cell = soup.find(id=f"calendar-cell-meta-{i}")
        assert "available" in calendar_cell.find("div").attrs.get("class")
        assert metapuzzles[i].title in calendar_cell.text
        assert metapuzzles[i].title in puzzle_list_table.text


def test_puzzle_list_view_supermeta(client, settings):
    supermeta = SuperMetaPuzzleFactory()

    # Prehunt: supermeta should not be displayed in calendar; no list table
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")

    calendar_cell = soup.find(id="calendar-cell-supermeta")
    assert "unavailable" in calendar_cell.find("div").attrs.get("class")
    assert supermeta.title not in calendar_cell.text

    # Hunt live: supermeta should be displayed in calendar and list table but as locked
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)

    # Anonymous user
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")

    calendar_cell = soup.find(id="calendar-cell-supermeta")
    assert "locked" in calendar_cell.find("div").attrs.get("class")
    assert supermeta.title not in calendar_cell.text
    assert "🔒" in calendar_cell.text
    assert not calendar_cell.find("a")

    list_row = soup.find(id="list-row-supermeta")
    assert supermeta.title not in list_row.text
    assert "🔒" in list_row.text
    assert not list_row.find("a")

    # Logged in user
    user = UserFactory()
    client.force_login(user)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")

    calendar_cell = soup.find(id="calendar-cell-supermeta")
    assert "locked" in calendar_cell.find("div").attrs.get("class")
    assert supermeta.title not in calendar_cell.text
    assert "🔒" in calendar_cell.text

    list_row = soup.find(id="list-row-supermeta")
    assert supermeta.title not in list_row.text
    assert "🔒" in list_row.text
    assert not list_row.find("a")

    # Now unlock the supermeta for the user
    supermeta_unlock(user)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")

    calendar_cell = soup.find(id="calendar-cell-supermeta")
    assert "available" in calendar_cell.find("div").attrs.get("class")
    assert supermeta.title in calendar_cell.text

    list_row = soup.find(id="list-row-supermeta")
    assert supermeta.title in list_row.text
    assert list_row.find("a")


def test_puzzle_list_view_supermeta_auto_unlock(client, settings):
    unlock_time = timezone.now() - timezone.timedelta(hours=1)
    supermeta = SuperMetaPuzzleFactory(auto_unlock_at=unlock_time)

    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)

    # Anonymous user: supermeta should be displayed as available in calendar and list table
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")

    calendar_cell = soup.find(id="calendar-cell-supermeta")
    assert "available" in calendar_cell.find("div").attrs.get("class")
    assert supermeta.title in calendar_cell.text

    list_row = soup.find(id="list-row-supermeta")
    assert supermeta.title in list_row.text
    assert list_row.find("a")

    # Logged in user: supermeta should be displayed as available in calendar and list table
    user = UserFactory()
    client.force_login(user)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")

    calendar_cell = soup.find(id="calendar-cell-supermeta")
    assert "available" in calendar_cell.find("div").attrs.get("class")
    assert supermeta.title in calendar_cell.text

    list_row = soup.find(id="list-row-supermeta")
    assert supermeta.title in list_row.text
    assert list_row.find("a")


def test_puzzle_list_view_secret_meta(client, settings):
    secret_meta = SecretMetaPuzzleFactory()

    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)

    # Anonymous user: secret meta should not be displayed in calendar or list table
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")

    assert secret_meta.title not in response.content.decode()
    calendar_cell = soup.find(id="calendar-cell-secret-meta")
    assert not calendar_cell
    list_row = soup.find(id="list-row-secret-meta")
    assert not list_row
    assert "secret_meta" not in response.content.decode()
    assert "secret-meta" not in response.content.decode()

    # Logged in user: secret meta should still not be displayed in calendar or list table
    user = UserFactory()
    client.force_login(user)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")

    assert secret_meta.title not in response.content.decode()
    calendar_cell = soup.find(id="calendar-cell-secret-meta")
    assert not calendar_cell
    list_row = soup.find(id="list-row-secret-meta")
    assert not list_row
    assert "secret_meta" not in response.content.decode()
    assert "secret-meta" not in response.content.decode()

    # Now unlock the secret meta for the user
    secret_meta_unlock(user)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")

    calendar_cell = soup.find(id="calendar-cell-secret-meta")
    assert "available" in calendar_cell.find("div").attrs.get("class")
    assert secret_meta.title in calendar_cell.text
    list_row = soup.find(id="list-row-secret-meta")
    assert secret_meta.title in list_row.text


def test_puzzle_list_view_hunt_ended(client, settings):
    """Stats are shown in list view"""
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    feeders = [
        FeederPuzzleFactory(
            calendar_day=i + 1,
            available_at=timezone.now() + timezone.timedelta(days=i - 10),
        )
        for i in range(4)
    ]

    for _ in range(3):
        team = UserFactory()
        guess_submit(feeders[0], team, feeders[0].answer + "WRONG")
        guess_submit(feeders[0], team, feeders[0].answer + "WRONG AGAIN")
        guess_submit(feeders[0], team, feeders[0].answer)

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    assert len(re.findall("3 solves", response.content.decode())) == 1
    assert len(re.findall("0 solves", response.content.decode())) == 3
    assert len(re.findall("6 incorrect guesses", response.content.decode())) == 1
    assert len(re.findall("0 incorrect guesses", response.content.decode())) == 3


def test_puzzle_list_view_story(client, settings):
    """Story content changes based on hunt state."""
    # Prehunt
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find("div", {"id": "story-section"})

    # Hunt live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find("div", {"id": "story-section"})


def test_puzzle_list_supermeta_symbol_spoilerfree(client, settings):
    """Test that supermeta symbol is spoiler-free in puzzle list view."""
    supermeta = SuperMetaPuzzleFactory(icon="🐧")

    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")

    list_row = soup.find(id="list-row-supermeta")
    # Symbol should not be present
    assert supermeta.symbol not in list_row.text
    assert supermeta.symbol_spoilerfree in list_row.text

    team = UserFactory()
    client.force_login(team)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    list_row = soup.find(id="list-row-supermeta")
    # Symbol should not be present
    assert supermeta.symbol not in list_row.text
    assert supermeta.symbol_spoilerfree in list_row.text

    # Now team unlocks supermeta
    supermeta_unlock(team)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    list_row = soup.find(id="list-row-supermeta")
    # Symbol should be present
    assert supermeta.symbol in list_row.text
    assert supermeta.symbol_spoilerfree not in list_row.text


def test_puzzle_list_tester_controls(client):
    """Test that tester controls appear in puzzle list view for testers and supertesters."""
    # Anonymous user should not see tester controls
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="tester-controls-container")

    user = UserFactory()
    client.force_login(user)

    # Regular user should not see tester controls at all
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="tester-controls-container")

    # Set user to tester
    user.is_tester = True
    user.save()

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(id="tester-controls-container")
    # Tester should see time travel controls but not toggle state controls
    assert soup.find(id="tester-time-travel-toggle")
    assert soup.find(id="tester-time-travel-form")
    assert not soup.find(id="tester-unlock-toggle")
    assert not soup.find(id="tester-unlock-panel")

    # Now set user to supertester
    user.is_supertester = True
    user.save()

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(id="tester-controls-container")
    # Supertester should see both time travel controls and toggle state controls
    assert soup.find(id="tester-time-travel-toggle")
    assert soup.find(id="tester-time-travel-form")
    assert soup.find(id="tester-unlock-toggle")
    assert soup.find(id="tester-unlock-panel")
    # Superuser should not see answer cheatsheet in list view
    assert not soup.find(id="tester-answer-toggle")
    assert not soup.find(id="tester-controls-answer-cheatsheet")


def test_puzzle_list_answers_not_present(client, settings):
    """Test that answers are not present in puzzle list view."""
    feeders = [
        FeederPuzzleFactory(
            title=f"Feeder Puzzle {i + 1}",
            calendar_day=i + 1,
            available_at=timezone.now() - timezone.timedelta(days=10),
            answer=f"ANSWER{ascii_uppercase[i]}",
        )
        for i in range(4)
    ]
    feeders[0].secret_answer = "SECRETANSWERA"
    feeders[0].save()
    feeders[2].secret_answer = "SECRETANSWERC"
    feeders[2].save()
    meta = MetaPuzzleFactory(meta_index=1, answer="METAANSWER")
    supermeta = SuperMetaPuzzleFactory(answer="SUPERMETAANSWER")
    SecretMetaPuzzleFactory(answer="SECRETMETAANSWER")

    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=10)

    user = UserFactory()
    client.force_login(user)

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    assert "ANSWERA" not in response.content.decode()
    assert "answera" not in response.content.decode()
    assert "SECRETANSWERA" not in response.content.decode()
    assert "secretanswera" not in response.content.decode()
    assert "ANSWERB" not in response.content.decode()
    assert "answerb" not in response.content.decode()
    assert "ANSWERC" not in response.content.decode()
    assert "answerc" not in response.content.decode()
    assert "ANSWERD" not in response.content.decode()
    assert "answerd" not in response.content.decode()
    assert "METAANSWER" not in response.content.decode()
    assert "metaanswer" not in response.content.decode()
    assert "SUPERMETAANSWER" not in response.content.decode()
    assert "supermetaanswer" not in response.content.decode()
    assert "SECRETMETAANSWER" not in response.content.decode()
    assert "secretmetaanswer" not in response.content.decode()

    # Another user should not affect this user seeing answers
    other_user = UserFactory()
    guess_submit(feeders[0], other_user, "ANSWERA")
    guess_submit(meta, other_user, "METAANSWER")
    guess_submit(supermeta, other_user, "SUPERMETAANSWER")

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    assert "ANSWERA" not in response.content.decode()
    assert "answera" not in response.content.decode()
    assert "SECRETANSWERA" not in response.content.decode()
    assert "secretanswera" not in response.content.decode()
    assert "ANSWERB" not in response.content.decode()
    assert "answerb" not in response.content.decode()
    assert "ANSWERC" not in response.content.decode()
    assert "answerc" not in response.content.decode()
    assert "SECRETANSWERC" not in response.content.decode()
    assert "secretanswerc" not in response.content.decode()
    assert "ANSWERD" not in response.content.decode()
    assert "answerd" not in response.content.decode()
    assert "METAANSWER" not in response.content.decode()
    assert "metaanswer" not in response.content.decode()
    assert "SUPERMETAANSWER" not in response.content.decode()
    assert "supermetaanswer" not in response.content.decode()
    assert "SECRETMETAANSWER" not in response.content.decode()
    assert "secretmetaanswer" not in response.content.decode()

    # User solves first puzzle but should not see others
    guess_submit(feeders[0], user, "ANSWERA")
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    assert "ANSWERA" in response.content.decode()
    assert "SECRETANSWERA" not in response.content.decode()
    assert "secretanswera" not in response.content.decode()
    assert "ANSWERB" not in response.content.decode()
    assert "answerb" not in response.content.decode()
    assert "ANSWERC" not in response.content.decode()
    assert "answerc" not in response.content.decode()
    assert "ANSWERD" not in response.content.decode()
    assert "answerd" not in response.content.decode()
    assert "METAANSWER" not in response.content.decode()
    assert "metaanswer" not in response.content.decode()
    assert "SUPERMETAANSWER" not in response.content.decode()
    assert "supermetaanswer" not in response.content.decode()
    assert "SECRETMETAANSWER" not in response.content.decode()
    assert "secretmetaanswer" not in response.content.decode()

    # User solves secret answer but should not see others
    guess_submit(feeders[0], user, "SECRETANSWERA")
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    assert "ANSWERA" in response.content.decode()
    assert "SECRETANSWERA" in response.content.decode()
    assert "ANSWERB" not in response.content.decode()
    assert "answerb" not in response.content.decode()
    assert "ANSWERC" not in response.content.decode()
    assert "answerc" not in response.content.decode()
    assert "SECRETANSWERC" not in response.content.decode()
    assert "secretanswerc" not in response.content.decode()
    assert "ANSWERD" not in response.content.decode()
    assert "answerd" not in response.content.decode()
    assert "METAANSWER" not in response.content.decode()
    assert "metaanswer" not in response.content.decode()
    assert "SUPERMETAANSWER" not in response.content.decode()
    assert "supermetaanswer" not in response.content.decode()
    assert "SECRETMETAANSWER" not in response.content.decode()
    assert "secretmetaanswer" not in response.content.decode()


def test_puzzle_list_no_secret_in_source(client, settings):
    """Test that 'secret' is not present in puzzle list view HTML if secrets are not discovered."""
    for i in range(5):
        FeederPuzzleFactory(
            title=f"Feeder Puzzle {i + 1}",
            available_at=timezone.now() - timezone.timedelta(days=1 + i),
        )
    for i in range(4):
        MetaPuzzleFactory(meta_index=i + 1)
    SecretMetaPuzzleFactory(title="The Secret Meta")
    SuperMetaPuzzleFactory(title="The Supermeta")

    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)

    user = UserFactory()
    client.force_login(user)

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    assert "secret" not in response.content.decode().lower()
