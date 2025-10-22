import re

from bs4 import BeautifulSoup
from django.test import Client
from django.urls import reverse
from django.utils import dateformat, timezone
import pytest
from pytest_django.asserts import assertRedirects, assertTemplateNotUsed, assertTemplateUsed

from huntsite.puzzles.factories import (
    CannedHintFactory,
    ErratumFactory,
    FeederPuzzleFactory,
    MetaPuzzleFactory,
    SecretMetaPuzzleFactory,
    SuperMetaPuzzleFactory,
)
from huntsite.puzzles.services import (
    guess_list_for_puzzle_and_user,
    guess_submit,
    secret_meta_unlock,
    supermeta_unlock,
)
from huntsite.users.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_puzzle_list_view_feeders(client):
    """Puzzle list view displays only available feeders in calendar and in list table based on
    available_at date."""

    puzzles = {
        i: FeederPuzzleFactory(
            calendar_day=i,
            available_at=timezone.now() + timezone.timedelta(days=i - 3.5),
        )
        for i in range(1, 4 + 1)
    }

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    puzzle_list_table = soup.find("table", id="puzzle-list")

    # Only puzzles 1, 2, 3 should be displayed in calendar
    for i in (1, 2, 3):
        calendar_cell = soup.find(id=f"calendar-cell-feeder-{i}")
        assert "available" in calendar_cell.find("div").attrs.get("class")
        assert puzzles[i].title in calendar_cell.text
        assert puzzles[i].title in puzzle_list_table.text

    # Puzzle 4 should not be displayed in calendar
    calendar_cell = soup.find("div", id="calendar-cell-feeder-4")
    assert "unavailable" in calendar_cell.find("div").attrs.get("class")
    assert puzzles[4].title not in calendar_cell.text
    assert puzzles[4].title not in puzzle_list_table.text


def test_puzzle_list_view_metas(client, settings):
    metapuzzles = {i: MetaPuzzleFactory(meta_index=i) for i in range(1, 4 + 1)}

    # Prehunt: no metapuzzles should be displayed in calendar or list table
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    puzzle_list_table = soup.find("table", id="puzzle-list")

    # No metapuzzles should be displayed in calendar or list table
    for i in (1, 2, 3, 4):
        calendar_cell = soup.find(id=f"calendar-cell-meta-{i}")
        assert "unavailable" in calendar_cell.find("div").attrs.get("class")
        assert metapuzzles[i].title not in calendar_cell.text
        assert metapuzzles[i].title not in puzzle_list_table.text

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

    # Prehunt: supermeta should not be displayed in calendar or list table
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    puzzle_list_table = soup.find("table", id="puzzle-list")

    calendar_cell = soup.find(id="calendar-cell-supermeta")
    assert "unavailable" in calendar_cell.find("div").attrs.get("class")
    assert supermeta.title not in calendar_cell.text
    assert supermeta.title not in puzzle_list_table.text

    # Hunt live: supermeta should be displayed in calendar and list table but as locked
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)

    # Anonymous user
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    puzzle_list_table = soup.find("table", id="puzzle-list")

    calendar_cell = soup.find(id="calendar-cell-supermeta")
    assert "locked" in calendar_cell.find("div").attrs.get("class")
    assert supermeta.title in calendar_cell.text
    assert not calendar_cell.find("a")
    assert supermeta.title in puzzle_list_table.text
    list_row = soup.find(id="list-row-supermeta")
    assert not list_row.find("a")

    # Logged in user
    user = UserFactory()
    client.force_login(user)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    puzzle_list_table = soup.find("table", id="puzzle-list")

    calendar_cell = soup.find(id="calendar-cell-supermeta")
    assert "locked" in calendar_cell.find("div").attrs.get("class")
    assert supermeta.title in calendar_cell.text
    assert supermeta.title in puzzle_list_table.text
    list_row = soup.find(id="list-row-supermeta")
    assert not list_row.find("a")

    # Now unlock the supermeta for the user
    supermeta_unlock(user)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    puzzle_list_table = soup.find("table", id="puzzle-list")

    calendar_cell = soup.find(id="calendar-cell-supermeta")
    assert "available" in calendar_cell.find("div").attrs.get("class")
    assert supermeta.title in calendar_cell.text
    assert supermeta.title in puzzle_list_table.text
    list_row = soup.find(id="list-row-supermeta")
    assert list_row.find("a")


def test_puzzle_list_view_secret_meta(client, settings):
    secret_meta = SecretMetaPuzzleFactory()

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

    _ = [
        FeederPuzzleFactory(
            calendar_day=i + 1,
            available_at=timezone.now() + timezone.timedelta(days=i - 10),
        )
        for i in range(4)
    ]

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    assert len(re.findall("0 solves", response.content.decode())) == 4
    assert len(re.findall("0 incorrect guesses", response.content.decode())) == 4


def test_puzzle_list_view_story(client, settings):
    """Story content changes based on hunt state."""
    # Prehunt
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find("div", {"id": "story-card"})

    # Hunt live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)

    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find("div", {"id": "story-card"})


def test_puzzle_detail_auth(client):
    """Puzzle detail page requires logged in user."""
    puzzle = FeederPuzzleFactory()

    response = client.get(puzzle.get_absolute_url())
    assertRedirects(response, f"/accounts/login/?next={puzzle.get_absolute_url()}")

    user = UserFactory()
    client.force_login(user)
    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    assert puzzle.title in response.content.decode()


def test_puzzle_detail_availability(client):
    """Puzzle detail page should be found if puzzle is available."""
    puzzle = FeederPuzzleFactory(available_at=timezone.now() + timezone.timedelta(days=1))

    user = UserFactory()
    client.force_login(user)

    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 404

    puzzle.available_at = timezone.now() - timezone.timedelta(days=1)
    puzzle.save()
    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    assert puzzle.title in response.content.decode()


def test_puzzle_detail_no_answer_in_source(client):
    """Puzzle detail should not include answer in HTML source if not solved."""
    user = UserFactory()
    client.force_login(user)

    puzzle1 = FeederPuzzleFactory(
        answer="SECRET", available_at=timezone.now() - timezone.timedelta(days=1)
    )
    response = client.get(puzzle1.get_absolute_url())
    assert response.status_code == 200
    assert puzzle1.answer not in response.content.decode()

    puzzle2 = FeederPuzzleFactory(
        answer="SECRET PHRASE", available_at=timezone.now() - timezone.timedelta(days=1)
    )
    response = client.get(puzzle2.get_absolute_url())
    assert response.status_code == 200
    assert puzzle2.answer not in response.content.decode()


def test_puzzle_detail_no_intermediate_answer_in_source(client):
    """Puzzle detail should not include answer or intermediate answers in HTML source if not
    solved."""
    puzzle = FeederPuzzleFactory(
        answer="SECRET",
        available_at=timezone.now() - timezone.timedelta(days=1),
        intermediate_answers=["INTERMEDIATE A", "INTERMEDIATE B"],
    )

    user = UserFactory()
    client.force_login(user)

    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    assert puzzle.answer not in response.content.decode()
    assert "SECRET" not in response.content.decode()
    assert "INTERMEDIATE A" not in response.content.decode()
    assert "INTERMEDIATEA" not in response.content.decode()
    assert "INTERMEDIATE B" not in response.content.decode()
    assert "INTERMEDIATEB" not in response.content.decode()


def test_puzzle_detail_errata(client):
    """Errata display correctly on puzzle detail page."""
    puzzle = FeederPuzzleFactory()

    user = UserFactory()
    client.force_login(user)

    # No errata
    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="errata")

    # Add one errata
    erratum1 = ErratumFactory(
        puzzle=puzzle, published_at=timezone.now() - timezone.timedelta(days=2)
    )
    assert erratum1 in puzzle.errata.all()
    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    card = soup.find(id="errata")
    assert card
    header = card.find(class_="card-header")
    assert header
    assert "Errata (1)" in header.text
    assert dateformat.format(erratum1.published_at, "M j, Y, g:i A T") in header.text
    entries = card.find(class_="card-content").find_all("p")
    assert len(entries) == 1
    assert dateformat.format(erratum1.published_at, "M j, Y, g:i A T") in entries[0].text
    assert erratum1.text in entries[0].text

    ## Add second newer erratum
    erratum2 = ErratumFactory(
        puzzle=puzzle, published_at=timezone.now() - timezone.timedelta(days=1)
    )
    assert set(puzzle.errata.all()) == {erratum2, erratum1}
    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    card = soup.find(id="errata")
    assert card
    header = card.find(class_="card-header")
    assert header
    assert "Errata (2)" in header.text
    # timestamp of newest erratum2 should be in header
    assert dateformat.format(erratum2.published_at, "M j, Y, g:i A T") in header.text
    assert dateformat.format(erratum1.published_at, "M j, Y, g:i A T") not in header.text
    entries = card.find(class_="card-content").find_all("p")
    assert len(entries) == 2
    # order should be erratum2, erratum1
    assert dateformat.format(erratum2.published_at, "M j, Y, g:i A T") in entries[0].text
    assert erratum2.text in entries[0].text
    assert dateformat.format(erratum1.published_at, "M j, Y, g:i A T") in entries[1].text
    assert erratum1.text in entries[1].text

    ## Add third erratum as oldest
    erratum3 = ErratumFactory(
        puzzle=puzzle, published_at=timezone.now() - timezone.timedelta(days=3)
    )
    assert set(puzzle.errata.all()) == {erratum2, erratum1, erratum3}
    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    card = soup.find(id="errata")
    assert card
    header = card.find(class_="card-header")
    assert header
    assert "Errata (3)" in header.text
    # erratum2 is still the newest
    assert dateformat.format(erratum2.published_at, "M j, Y, g:i A T") in header.text
    assert dateformat.format(erratum1.published_at, "M j, Y, g:i A T") not in header.text
    assert dateformat.format(erratum3.published_at, "M j, Y, g:i A T") not in header.text
    entries = card.find(class_="card-content").find_all("p")
    assert len(entries) == 3
    # order should be erratum2, erratum1, erratum3
    assert dateformat.format(erratum2.published_at, "M j, Y, g:i A T") in entries[0].text
    assert erratum2.text in entries[0].text
    assert dateformat.format(erratum1.published_at, "M j, Y, g:i A T") in entries[1].text
    assert erratum1.text in entries[1].text
    assert dateformat.format(erratum3.published_at, "M j, Y, g:i A T") in entries[2].text
    assert erratum3.text in entries[2].text


def test_puzzle_detail_canned_hints(client):
    """Canned hints display correctly on puzzle detail page."""
    puzzle = FeederPuzzleFactory()

    user = UserFactory()
    client.force_login(user)

    # No canned hints
    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="canned-hints")

    # Add one canned hint, no hint release
    CannedHintFactory(puzzle=puzzle, keywords="KEYWORD-A", text="HINT-A", order_by=1)
    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="canned-hints")

    # Before hint release
    puzzle.canned_hints_available_at = timezone.now() + timezone.timedelta(days=1)
    puzzle.save()
    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="canned-hints")

    # After hint release
    puzzle.canned_hints_available_at = timezone.now() - timezone.timedelta(days=1)
    puzzle.save()
    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    card = soup.find(id="canned-hints")
    assert card
    header = card.find(class_="card-header")
    assert header
    assert "Hints" in header.text
    entries = card.find(class_="card-content").find("tbody").find_all("tr")
    assert len(entries) == 1
    assert "KEYWORD" in entries[0].text
    assert "HINT" in entries[0].text

    ## Add second and third canned hint
    CannedHintFactory(puzzle=puzzle, keywords="KEYWORD-B", text="HINT-B", order_by=0)
    CannedHintFactory(puzzle=puzzle, keywords="KEYWORD-C", text="HINT-C", order_by=2)
    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    card = soup.find(id="canned-hints")
    assert card
    header = card.find(class_="card-header")
    assert header
    assert "Hints" in header.text
    entries = card.find(class_="card-content").find("tbody").find_all("tr")
    assert len(entries) == 3
    assert "KEYWORD-B" in entries[0].text
    assert "HINT-B" in entries[0].text
    assert "KEYWORD-A" in entries[1].text
    assert "HINT-A" in entries[1].text
    assert "KEYWORD-C" in entries[2].text
    assert "HINT-C" in entries[2].text


def test_puzzle_guess_submit_auth(client):
    """Puzzle guess submission requires logged in user."""
    puzzle = FeederPuzzleFactory(available_at=timezone.now() - timezone.timedelta(days=1))

    response = client.post(puzzle.get_absolute_url(), data={"guess": "test"})
    assertRedirects(response, f"/accounts/login/?next={puzzle.get_absolute_url()}")

    user = UserFactory()
    client.force_login(user)
    response = client.post(puzzle.get_absolute_url(), data={"guess": "I AM GUESSING"})
    assert response.status_code == 200
    assert "I AM GUESSING" in response.content.decode()


def test_puzzle_guess_submit(client):
    puzzle = FeederPuzzleFactory(
        available_at=timezone.now() - timezone.timedelta(days=1),
        answer="FELIZ NAVIDAD",
    )

    user = UserFactory()
    client.force_login(user)

    # Incorrect guess
    response = client.post(puzzle.get_absolute_url(), data={"guess": "I AM GUESSING"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 1
    assertTemplateUsed(response, "partials/puzzle_guess_list.html")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 1
    assert "I AM GUESSING" in guess_rows[0].text
    assert "Incorrect" in guess_rows[0].text
    eval_message = soup.find(id="evaluation-message")
    assert "Incorrect" in eval_message.text

    # Second incorrect guess
    response = client.post(puzzle.get_absolute_url(), data={"guess": "ANOTHER GUESS"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 2
    assertTemplateUsed(response, "partials/puzzle_guess_list.html")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 2
    assert "ANOTHER GUESS" in guess_rows[0].text
    assert "Incorrect" in guess_rows[0].text
    eval_message = soup.find(id="evaluation-message")
    assert "Incorrect" in eval_message.text

    # Repeated guess
    response = client.post(puzzle.get_absolute_url(), data={"guess": "ANOTHER GUESS"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 2
    assertTemplateUsed(response, "partials/puzzle_guess_list.html")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 2
    eval_message = soup.find(id="evaluation-message")
    assert "already submitted" in eval_message.text

    # Correct answer
    response = client.post(puzzle.get_absolute_url(), data={"guess": "FELIZ NAVIDAD"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 3
    assertTemplateUsed(response, "partials/puzzle_guess_list.html")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 3
    assert "FELIZ NAVIDAD" in guess_rows[0].text
    assert "Correct" in guess_rows[0].text
    eval_message = soup.find(id="evaluation-message")
    assert "Correct" in eval_message.text


def test_puzzle_guess_submit_intermediate_answer(client):
    puzzle = FeederPuzzleFactory(
        available_at=timezone.now() - timezone.timedelta(days=1),
        answer="FELIZ NAVIDAD",
        intermediate_answers=[
            "SNOWFLAKE",
            {"answer": "JINGLE BELLS", "label": "Jingle all the way"},
            {"answer": "LET IT GO", "message": "Can't hold it back anymore."},
        ],
    )

    user = UserFactory()
    client.force_login(user)

    # Incorrect guess
    response = client.post(puzzle.get_absolute_url(), data={"guess": "I AM GUESSING"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 1
    assertTemplateUsed(response, "partials/puzzle_guess_list.html")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 1
    assert "I AM GUESSING" in guess_rows[0].text
    assert "Incorrect" in guess_rows[0].text
    eval_message = soup.find(id="evaluation-message")
    assert "Incorrect" in eval_message.text

    # Intermediate answer guess
    response = client.post(puzzle.get_absolute_url(), data={"guess": "SNOWFLAKE"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 2
    assertTemplateUsed(response, "partials/puzzle_guess_list.html")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 2
    assert "SNOWFLAKE" in guess_rows[0].text
    assert "Intermediate answer" in guess_rows[0].text
    eval_message = soup.find(id="evaluation-message")
    assert "intermediate" in eval_message.text

    # Intermediate answer guess with override label
    response = client.post(puzzle.get_absolute_url(), data={"guess": "JINGLE BELLS"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 3
    assertTemplateUsed(response, "partials/puzzle_guess_list.html")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 3
    assert "JINGLE BELLS" in guess_rows[0].text
    assert "Jingle all the way" in guess_rows[0].text
    eval_message = soup.find(id="evaluation-message")
    assert "intermediate" in eval_message.text

    # Intermediate answer guess with override message
    response = client.post(puzzle.get_absolute_url(), data={"guess": "LET IT GO"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 4
    assertTemplateUsed(response, "partials/puzzle_guess_list.html")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 4
    assert "LET IT GO" in guess_rows[0].text
    assert "Intermediate answer" in guess_rows[0].text
    eval_message = soup.find(id="evaluation-message")
    assert "Can't hold it back anymore" in eval_message.text

    # Correct answer
    response = client.post(puzzle.get_absolute_url(), data={"guess": "FELIZ NAVIDAD"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 5
    assertTemplateUsed(response, "partials/puzzle_guess_list.html")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 5
    assert "FELIZ NAVIDAD" in guess_rows[0].text
    assert "Correct" in guess_rows[0].text
    eval_message = soup.find(id="evaluation-message")
    assert "Correct" in eval_message.text


def test_puzzle_answer_checker_hunt_state(settings):
    """Serverside answer checker while hunt is live, clientside answer checker while hunt is
    ended."""
    # Set up puzzle
    puzzle = FeederPuzzleFactory(available_at=timezone.now() - timezone.timedelta(days=1))
    # Set up users
    anon_client = Client()
    user = UserFactory()
    user_client = Client()
    user_client.force_login(user)

    ## Hunt state is live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)

    # Anon user can't access puzzle detail page
    response = anon_client.get(puzzle.get_absolute_url())
    assert response.status_code == 302  # redirect to login
    # Registered user can access puzzle detail page
    response = user_client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    assert puzzle.title in response.content.decode()
    assert "Solves" not in response.content.decode()
    assert "Incorrect guesses" not in response.content.decode()
    assert puzzle.get_solution_absolute_url() not in response.content.decode()
    assert "SERVERSIDE ANSWER CHECKER" in response.content.decode()
    assert "CLIENTSIDE ANSWER CHECKER" not in response.content.decode()
    # Registered user can submit guess
    response = user_client.post(puzzle.get_absolute_url(), data={"guess": "I AM GUESSING"})
    assert response.status_code == 200

    ## Hunt state is ended
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    # Both users can access puzzle detail page
    for client in (anon_client, user_client):
        response = client.get(puzzle.get_absolute_url())
        assert response.status_code == 200
        assert puzzle.title in response.content.decode()
        assert "Solves: 0" in response.content.decode()
        assert "Incorrect guesses: 1" in response.content.decode()
        assert puzzle.get_solution_absolute_url() in response.content.decode()
        assert "SERVERSIDE ANSWER CHECKER" not in response.content.decode()
        assert "CLIENTSIDE ANSWER CHECKER" in response.content.decode()
    # User can't submit guesses anymore
    response = user_client.post(puzzle.get_absolute_url(), data={"guess": "STILL GUESSING"})
    assert response.status_code == 403


def test_puzzle_solution_page(settings):
    # Set up puzzle
    puzzle = FeederPuzzleFactory(available_at=timezone.now() - timezone.timedelta(days=1))
    # Set up users
    anon_client = Client()
    user = UserFactory()
    user_client = Client()
    user_client.force_login(user)

    ## Hunt state is live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)
    # No one can access puzzle solution page
    for client in (anon_client, user_client):
        assert client.get(puzzle.get_solution_absolute_url()).status_code == 404

    ## Hunt state is ended
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)
    # Both users can access puzzle detail page
    for client in (anon_client, user_client):
        assert client.get(puzzle.get_solution_absolute_url()).status_code == 200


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


def test_puzzle_detail_tester_controls(client):
    """Test that tester controls appear in puzzle detail view for testers and supertesters."""
    puzzle = FeederPuzzleFactory(available_at=timezone.now() - timezone.timedelta(days=1))

    # Anonymous user should not see tester controls
    response = client.get(puzzle.get_absolute_url(), follow=True)
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="tester-controls-container")

    user = UserFactory()
    client.force_login(user)

    # Regular user should not see tester controls at all
    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="tester-controls-container")

    # Set user to tester
    user.is_tester = True
    user.save()

    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(id="tester-controls-container")
    # Tester should see time travel controls but not answer cheatsheet
    assert soup.find(id="tester-time-travel-toggle")
    assert soup.find(id="tester-time-travel-form")
    assert not soup.find(id="tester-answer-toggle")
    assert not soup.find(id="tester-controls-answer-cheatsheet")

    # Now set user to supertester
    user.is_supertester = True
    user.save()

    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(id="tester-controls-container")
    # Supertester should see both time travel controls and toggle state controls
    assert soup.find(id="tester-time-travel-toggle")
    assert soup.find(id="tester-time-travel-form")
    assert soup.find(id="tester-answer-toggle")
    assert soup.find(id="tester-controls-answer-cheatsheet")
