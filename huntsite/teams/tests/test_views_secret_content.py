from string import ascii_uppercase

from bs4 import BeautifulSoup
from django.urls import reverse
from django.utils import timezone
import pytest

from huntsite.puzzles.factories import (
    FeederPuzzleFactory,
    SecretMetaPuzzleFactory,
    SuperMetaPuzzleFactory,
    TestsolveFactory,
)
from huntsite.puzzles.services import (
    guess_submit,
    secret_meta_unlock,
    secrets_mark_discovered,
    supermeta_unlock,
)
import huntsite.teams.views as team_views
from huntsite.users.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_secret_content_view_access(client):
    """Test that only organizers can access the secret content page."""
    team1 = UserFactory(team_name="Team 1")
    team2 = UserFactory(team_name="Team 2")
    organizer = UserFactory(team_name="Organizer", is_organizer=True)
    puzzle = FeederPuzzleFactory(answer="ANSWER", secret_answer="SECRET ANSWER")
    SecretMetaPuzzleFactory(answer="SECRET META ANSWER")
    SuperMetaPuzzleFactory(answer="SUPER ANSWER", secret_answer="SUPER SECRET ANSWER")

    # Anonymous user cannot access the secret content page
    response = client.get(reverse("secret_content"))
    assert response.status_code == 404

    # Regular user cannot access the secret content page
    client.force_login(team1)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 404

    # Regular user solves the puzzle's straight answer but still cannot access the secret content
    # page
    guess_submit(puzzle=puzzle, user=team1, guess_text=puzzle.answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 404

    # Regular user solves the puzzle's secret answer and now can access the secret content page
    guess_submit(puzzle=puzzle, user=team1, guess_text=puzzle.secret_answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200

    # Second user directly solves the secret answer and can access the secret content page
    client.force_login(team2)
    guess_submit(puzzle=puzzle, user=team2, guess_text=puzzle.secret_answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200

    # Organizer can access the secret secret content page
    client.force_login(organizer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200


def test_secret_content_view_secret_meta_post_story(client):
    """Test that the secret meta post-story content is shown only after solving the secret meta."""
    team1 = UserFactory(team_name="Team 1")
    secret_meta = SecretMetaPuzzleFactory(answer="SECRET META ANSWER")
    SuperMetaPuzzleFactory(answer="SUPER ANSWER", secret_answer="SUPER SECRET ANSWER")
    secrets_mark_discovered(team1)

    # Team 1 has not solved the secret meta yet
    client.force_login(team1)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="secret-meta-post-flavortext")

    # Now Team 1 has solved the secret meta
    guess_submit(puzzle=secret_meta, user=team1, guess_text=secret_meta.answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    post_story_div = soup.find(id="secret-meta-post-flavortext")
    assert post_story_div


def test_secret_content_view_secret_discord_notification(client, settings):
    """Test that the secret Discord notification is shown only after unlocking the secret meta."""
    FeederPuzzleFactory(answer="FEEDER ANSWER", secret_answer="FEEDER SECRET ANSWER")
    SecretMetaPuzzleFactory(answer="SECRET META ANSWER")
    SuperMetaPuzzleFactory(answer="SUPER ANSWER", secret_answer="SUPER SECRET ANSWER")
    settings.DISCORD_SECRET_SERVER_LINK = "https://secret-discord.adventhunt.com"

    team1 = UserFactory(team_name="Team 1")
    puzzle_state = team1.puzzle_state
    secrets_mark_discovered(team1)

    # Team 1 has not unlocked the secret meta yet
    puzzle_state.refresh_from_db()
    assert not team1.puzzle_state.has_secret_meta_unlocked
    client.force_login(team1)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="secret-discord-note")
    assert "secret-discord.adventhunt.com" not in response.content.decode()

    # Now Team 1 has unlocked the secret meta
    secret_meta_unlock(user=team1)
    puzzle_state.refresh_from_db()
    assert team1.puzzle_state.has_secret_meta_unlocked
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    notification_div = soup.find(id="secret-discord-note")
    assert notification_div
    assert "secret-discord.adventhunt.com" in notification_div.decode_contents()

    # Unset the secret Discord link setting, it should go away
    settings.DISCORD_SECRET_SERVER_LINK = None
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="secret-discord-note")
    assert "secret-discord.adventhunt.com" not in response.content.decode()


def test_secret_content_view_puzzle_list_filtering(client):
    """Test that the "Discovered Secrets" list shows only puzzles that should be visible to a
    user."""
    team1 = UserFactory(team_name="Team 1")

    feeders = []
    for i in range(7):
        feeders.append(
            FeederPuzzleFactory(
                answer=f"FEEDER {ascii_uppercase[i]} ANSWER",
                secret_answer=f"FEEDER {ascii_uppercase[i]} SECRET ANSWER",
                calendar_day=2 * (i + 1),
            )
        )
    secret_meta = SecretMetaPuzzleFactory(answer="SECRET META ANSWER")
    supermeta = SuperMetaPuzzleFactory(answer="SUPER ANSWER", secret_answer="SUPER SECRET ANSWER")

    # Team 1 has only solved first secret puzzle (1)
    guess_submit(puzzle=feeders[0], user=team1, guess_text=feeders[0].secret_answer)

    client.force_login(team1)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    puzzle_list = soup.find("table", id="puzzle-list")
    puzzle_rows = puzzle_list.find("tbody").find_all("tr", attrs={"data-row-vis": True})
    # Expect: feeders[0], unknown
    assert len(puzzle_rows) == 2
    assert puzzle_rows[0]["data-row-vis"] == feeders[0].natural_key_slug
    assert puzzle_rows[1]["data-row-vis"] == "unknown"

    # Now Team 1 has solved the fourth feeder (2)
    guess_submit(puzzle=feeders[3], user=team1, guess_text=feeders[3].secret_answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    puzzle_list = soup.find("table", id="puzzle-list")
    puzzle_rows = puzzle_list.find("tbody").find_all("tr", attrs={"data-row-vis": True})
    # Expect: feeders[0], hinted x 2, feeders[3], unknown
    assert len(puzzle_rows) == 5
    assert puzzle_rows[0]["data-row-vis"] == feeders[0].natural_key_slug
    assert puzzle_rows[1]["data-row-vis"] == "hinted"
    assert puzzle_rows[2]["data-row-vis"] == "hinted"
    assert puzzle_rows[3]["data-row-vis"] == feeders[3].natural_key_slug
    assert puzzle_rows[4]["data-row-vis"] == "unknown"

    # Now Team 1 has solved the fifth feeder (3)
    # This also unlocks the secret meta
    guess_submit(puzzle=feeders[4], user=team1, guess_text=feeders[4].secret_answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    puzzle_list = soup.find("table", id="puzzle-list")
    puzzle_rows = puzzle_list.find("tbody").find_all("tr", attrs={"data-row-vis": True})
    # Expect: feeders[0], hinted x 2, feeders[3], feeders[4], unknown, secret_meta
    assert len(puzzle_rows) == 7
    assert puzzle_rows[0]["data-row-vis"] == feeders[0].natural_key_slug
    assert puzzle_rows[1]["data-row-vis"] == "hinted"
    assert puzzle_rows[2]["data-row-vis"] == "hinted"
    assert puzzle_rows[3]["data-row-vis"] == feeders[3].natural_key_slug
    assert puzzle_rows[4]["data-row-vis"] == feeders[4].natural_key_slug
    assert puzzle_rows[5]["data-row-vis"] == "unknown"
    assert puzzle_rows[6]["data-row-vis"] == secret_meta.natural_key_slug
    assert secret_meta.answer not in puzzle_rows[6].text

    # Now Team 1 has solved the secret meta
    guess_submit(puzzle=secret_meta, user=team1, guess_text=secret_meta.answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    puzzle_list = soup.find("table", id="puzzle-list")
    puzzle_rows = puzzle_list.find("tbody").find_all("tr", attrs={"data-row-vis": True})
    # Expect: feeders[0], hinted x 2, feeders[3], feeders[4], unknown, secret_meta
    assert len(puzzle_rows) == 7
    assert puzzle_rows[0]["data-row-vis"] == feeders[0].natural_key_slug
    assert puzzle_rows[1]["data-row-vis"] == "hinted"
    assert puzzle_rows[2]["data-row-vis"] == "hinted"
    assert puzzle_rows[3]["data-row-vis"] == feeders[3].natural_key_slug
    assert puzzle_rows[4]["data-row-vis"] == feeders[4].natural_key_slug
    assert puzzle_rows[5]["data-row-vis"] == "unknown"
    assert puzzle_rows[6]["data-row-vis"] == secret_meta.natural_key_slug
    assert secret_meta.answer in puzzle_rows[6].text

    # Now they solve the supermeta secret
    supermeta_unlock(user=team1)
    guess_submit(puzzle=supermeta, user=team1, guess_text=supermeta.secret_answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    puzzle_list = soup.find("table", id="puzzle-list")
    puzzle_rows = puzzle_list.find("tbody").find_all("tr", attrs={"data-row-vis": True})
    # Expect: feeders[0], hinted x 2, feeders[3], feeders[4], unknown, secret_meta
    assert len(puzzle_rows) == 8
    assert puzzle_rows[0]["data-row-vis"] == feeders[0].natural_key_slug
    assert puzzle_rows[1]["data-row-vis"] == "hinted"
    assert puzzle_rows[2]["data-row-vis"] == "hinted"
    assert puzzle_rows[3]["data-row-vis"] == feeders[3].natural_key_slug
    assert puzzle_rows[4]["data-row-vis"] == feeders[4].natural_key_slug
    assert puzzle_rows[5]["data-row-vis"] == "unknown"
    assert puzzle_rows[6]["data-row-vis"] == secret_meta.natural_key_slug
    assert puzzle_rows[7]["data-row-vis"] == supermeta.natural_key_slug


def test_secret_content_view_leaderboard_puzzle_filtering(client):
    """Test that the secret leaderboard shows the right columns that should be visible to a
    user."""
    team1 = UserFactory(team_name="Team 1")
    team2 = UserFactory(team_name="Team 2")
    team_tryhard = UserFactory(team_name="Team Tryhard")

    feeders = []
    for i in range(7):
        feeders.append(
            FeederPuzzleFactory(
                answer=f"FEEDER {ascii_uppercase[i]} ANSWER",
                secret_answer=f"FEEDER {ascii_uppercase[i]} SECRET ANSWER",
                calendar_day=2 * (i + 1),
            )
        )
    secret_meta = SecretMetaPuzzleFactory(answer="SECRET META ANSWER")
    supermeta = SuperMetaPuzzleFactory(answer="SUPER ANSWER", secret_answer="SUPER SECRET ANSWER")

    def _assert_columns_match_helper(
        header_cells: list,
        leaderboard_table: BeautifulSoup,
        tester_leaderboard_table: BeautifulSoup,
    ):
        """Helper to assert that the columns in the header match those in the body."""
        body_rows = leaderboard_table.find("tbody").find_all("tr")
        for row in body_rows:
            cells = row.find_all("td", attrs={"data-col-vis": True})
            assert [cell["data-col-vis"] for cell in cells] == [
                cell["data-col-vis"] for cell in header_cells
            ]
        # Tester leaderboard should show the same columns
        tester_table = tester_leaderboard_table
        tester_header_cells = tester_table.find("thead").find_all(
            "th", attrs={"data-col-vis": True}
        )
        assert [cell["data-col-vis"] for cell in header_cells] == [
            cell["data-col-vis"] for cell in tester_header_cells
        ]
        # Tester body should also match
        tester_body_rows = tester_table.find("tbody").find_all("tr")
        for row in tester_body_rows:
            cells = row.find_all("td", attrs={"data-col-vis": True})
            assert [cell["data-col-vis"] for cell in cells] == [
                cell["data-col-vis"] for cell in header_cells
            ]

    # Team Tryhard has solved everything
    for puzzle in feeders:
        guess_submit(puzzle=puzzle, user=team_tryhard, guess_text=puzzle.secret_answer)
    guess_submit(puzzle=secret_meta, user=team_tryhard, guess_text=secret_meta.answer)
    guess_submit(puzzle=supermeta, user=team_tryhard, guess_text=supermeta.secret_answer)

    client.force_login(team_tryhard)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find("table", id="secret-leaderboard")
    header_cells = table.find("thead").find_all("th", attrs={"data-col-vis": True})
    # Expect all feeders, secret meta, supermeta are visible
    assert len(header_cells) == len(feeders) + 2
    for i, puzzle in enumerate(feeders):
        assert header_cells[i]["data-col-vis"] == puzzle.natural_key_slug
    assert header_cells[-2]["data-col-vis"] == secret_meta.natural_key_slug
    assert header_cells[-1]["data-col-vis"] == supermeta.natural_key_slug
    # Body rows and tester leaderboard should show the same columns
    _assert_columns_match_helper(
        header_cells,
        leaderboard_table=table,
        tester_leaderboard_table=soup.find("table", id="tester-secret-leaderboard"),
    )

    # Team 1 has only solved first secret puzzle (1)
    guess_submit(puzzle=feeders[0], user=team1, guess_text=feeders[0].secret_answer)

    client.force_login(team1)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find("table", id="secret-leaderboard")
    header_cells = table.find("thead").find_all("th", attrs={"data-col-vis": True})
    # Expect: feeders[0], unknown
    assert len(header_cells) == 2
    assert header_cells[0]["data-col-vis"] == feeders[0].natural_key_slug
    assert header_cells[1]["data-col-vis"] == "unknown"
    # Body rows and tester leaderboard should show the same columns
    _assert_columns_match_helper(
        header_cells,
        leaderboard_table=table,
        tester_leaderboard_table=soup.find("table", id="tester-secret-leaderboard"),
    )

    # Team 1 now solves last feeder (2)
    guess_submit(puzzle=feeders[-1], user=team1, guess_text=feeders[-1].secret_answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find("table", id="secret-leaderboard")
    header_cells = table.find("thead").find_all("th", attrs={"data-col-vis": True})
    # Expect: feeders[0], hinted x 5, feeders[6]
    assert len(header_cells) == 7
    assert header_cells[0]["data-col-vis"] == feeders[0].natural_key_slug
    for i in range(1, 6):
        assert header_cells[i]["data-col-vis"] == "hinted"
    assert header_cells[6]["data-col-vis"] == feeders[6].natural_key_slug
    # Body rows and tester leaderboard should show the same columns
    _assert_columns_match_helper(
        header_cells,
        leaderboard_table=table,
        tester_leaderboard_table=soup.find("table", id="tester-secret-leaderboard"),
    )

    # Team 1 now solves the third feeder (3)
    # This also unlocks the secret meta
    guess_submit(puzzle=feeders[2], user=team1, guess_text=feeders[2].secret_answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find("table", id="secret-leaderboard")
    header_cells = table.find("thead").find_all("th", attrs={"data-col-vis": True})
    # Expect: feeders[0], hinted, feeders[2], hinted x 3, feeders[6], secret_meta
    assert len(header_cells) == 8
    assert header_cells[0]["data-col-vis"] == feeders[0].natural_key_slug
    assert header_cells[1]["data-col-vis"] == "hinted"
    assert header_cells[2]["data-col-vis"] == feeders[2].natural_key_slug
    assert header_cells[3]["data-col-vis"] == "hinted"
    assert header_cells[4]["data-col-vis"] == "hinted"
    assert header_cells[5]["data-col-vis"] == "hinted"
    assert header_cells[6]["data-col-vis"] == feeders[6].natural_key_slug
    assert header_cells[7]["data-col-vis"] == secret_meta.natural_key_slug
    # Body rows and tester leaderboard should show the same columns
    _assert_columns_match_helper(
        header_cells,
        leaderboard_table=table,
        tester_leaderboard_table=soup.find("table", id="tester-secret-leaderboard"),
    )

    # Team 1 now solves the second feeder (4)
    guess_submit(puzzle=feeders[1], user=team1, guess_text=feeders[1].secret_answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find("table", id="secret-leaderboard")
    header_cells = table.find("thead").find_all("th", attrs={"data-col-vis": True})
    # Expect: feeders[0], feeders[1], feeders[2], hinted, feeders[-1], secret_meta
    assert len(header_cells) == 8
    assert header_cells[0]["data-col-vis"] == feeders[0].natural_key_slug
    assert header_cells[1]["data-col-vis"] == feeders[1].natural_key_slug
    assert header_cells[2]["data-col-vis"] == feeders[2].natural_key_slug
    assert header_cells[3]["data-col-vis"] == "hinted"
    assert header_cells[4]["data-col-vis"] == "hinted"
    assert header_cells[5]["data-col-vis"] == "hinted"
    assert header_cells[6]["data-col-vis"] == feeders[6].natural_key_slug
    assert header_cells[7]["data-col-vis"] == secret_meta.natural_key_slug
    # Body rows and tester leaderboard should show the same columns
    _assert_columns_match_helper(
        header_cells,
        leaderboard_table=table,
        tester_leaderboard_table=soup.find("table", id="tester-secret-leaderboard"),
    )

    # Team 2 solved the second feeder (1)
    guess_submit(puzzle=feeders[1], user=team2, guess_text=feeders[1].secret_answer)
    client.force_login(team2)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find("table", id="secret-leaderboard")
    header_cells = table.find("thead").find_all("th", attrs={"data-col-vis": True})
    # Expect: hinted, feeders[1], hinted
    assert len(header_cells) == 3
    assert header_cells[0]["data-col-vis"] == "hinted"
    assert header_cells[1]["data-col-vis"] == feeders[1].natural_key_slug
    assert header_cells[2]["data-col-vis"] == "unknown"
    # Body rows and tester leaderboard should show the same columns
    _assert_columns_match_helper(
        header_cells,
        leaderboard_table=table,
        tester_leaderboard_table=soup.find("table", id="tester-secret-leaderboard"),
    )

    # Now Team 2 solves fourth feeder (2)
    guess_submit(puzzle=feeders[3], user=team2, guess_text=feeders[3].secret_answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find("table", id="secret-leaderboard")
    header_cells = table.find("thead").find_all("th", attrs={"data-col-vis": True})
    # Expect: hinted, feeders[1], hinted, feeders[4], unknown
    assert len(header_cells) == 5
    assert header_cells[0]["data-col-vis"] == "hinted"
    assert header_cells[1]["data-col-vis"] == feeders[1].natural_key_slug
    assert header_cells[2]["data-col-vis"] == "hinted"
    assert header_cells[3]["data-col-vis"] == feeders[3].natural_key_slug
    assert header_cells[4]["data-col-vis"] == "unknown"
    # Body rows and tester leaderboard should show the same columns
    _assert_columns_match_helper(
        header_cells,
        leaderboard_table=table,
        tester_leaderboard_table=soup.find("table", id="tester-secret-leaderboard"),
    )

    # Now Team 2 solves the third feeder (3)
    # This also unlocks the secret meta
    guess_submit(puzzle=feeders[2], user=team2, guess_text=feeders[2].secret_answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find("table", id="secret-leaderboard")
    header_cells = table.find("thead").find_all("th", attrs={"data-col-vis": True})
    # Expect: hinted, feeders[1], feeders[2], feeders[3], unknown, secret_meta
    assert len(header_cells) == 6
    assert header_cells[0]["data-col-vis"] == "hinted"
    assert header_cells[1]["data-col-vis"] == feeders[1].natural_key_slug
    assert header_cells[2]["data-col-vis"] == feeders[2].natural_key_slug
    assert header_cells[3]["data-col-vis"] == feeders[3].natural_key_slug
    assert header_cells[4]["data-col-vis"] == "unknown"
    assert header_cells[5]["data-col-vis"] == secret_meta.natural_key_slug
    # Body rows and tester leaderboard should show the same columns
    _assert_columns_match_helper(
        header_cells,
        leaderboard_table=table,
        tester_leaderboard_table=soup.find("table", id="tester-secret-leaderboard"),
    )
    # Secret meta cells should be all question marks
    secret_meta_cells = table.find_all("td", attrs={"data-col-vis": secret_meta.natural_key_slug})
    for cell in secret_meta_cells:
        assert cell.text.strip() == "?"

    # Now Team 2 solves the secret meta
    guess_submit(puzzle=secret_meta, user=team2, guess_text=secret_meta.answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find("table", id="secret-leaderboard")
    header_cells = table.find("thead").find_all("th", attrs={"data-col-vis": True})
    # Expect: hinted, feeders[1], hinted x 3, feeders[-2], unknown, secret_meta
    assert len(header_cells) == 6
    assert header_cells[0]["data-col-vis"] == "hinted"
    assert header_cells[1]["data-col-vis"] == feeders[1].natural_key_slug
    assert header_cells[2]["data-col-vis"] == feeders[2].natural_key_slug
    assert header_cells[3]["data-col-vis"] == feeders[3].natural_key_slug
    assert header_cells[4]["data-col-vis"] == "unknown"
    assert header_cells[5]["data-col-vis"] == secret_meta.natural_key_slug
    # Body rows and tester leaderboard should show the same columns
    _assert_columns_match_helper(
        header_cells,
        leaderboard_table=table,
        tester_leaderboard_table=soup.find("table", id="tester-secret-leaderboard"),
    )
    # Secret meta cells should now show solves
    secret_meta_cells = table.find_all("td", attrs={"data-col-vis": secret_meta.natural_key_slug})
    for cell in secret_meta_cells:
        assert cell.text.strip() in ("", "🔍")

    # Now Team 2 solves the supermeta
    guess_submit(puzzle=supermeta, user=team2, guess_text=supermeta.secret_answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find("table", id="secret-leaderboard")
    header_cells = table.find("thead").find_all("th", attrs={"data-col-vis": True})
    # Expect: hinted, feeders[1], hinted x 3, feeders[-2], unknown, secret_meta, supermeta
    assert len(header_cells) == 7
    assert header_cells[0]["data-col-vis"] == "hinted"
    assert header_cells[1]["data-col-vis"] == feeders[1].natural_key_slug
    assert header_cells[2]["data-col-vis"] == feeders[2].natural_key_slug
    assert header_cells[3]["data-col-vis"] == feeders[3].natural_key_slug
    assert header_cells[4]["data-col-vis"] == "unknown"
    assert header_cells[5]["data-col-vis"] == secret_meta.natural_key_slug
    assert header_cells[6]["data-col-vis"] == supermeta.natural_key_slug
    # Body rows and tester leaderboard should show the same columns
    _assert_columns_match_helper(
        header_cells,
        leaderboard_table=table,
        tester_leaderboard_table=soup.find("table", id="tester-secret-leaderboard"),
    )


def test_secret_content_view_leaderboard_correct_teams(client):
    """Privileged users shouldn't show up on leaderboard."""
    team1 = UserFactory(team_name="Team 1")
    team2 = UserFactory(team_name="Team 2")
    team3 = UserFactory(team_name="Team 3")
    tester = UserFactory(team_name="Team Test", is_tester=True)
    was_tester = UserFactory(team_name="Team WasTester", was_tester=True)
    supertester = UserFactory(team_name="Team Supertester", is_superuser=True)
    organizer = UserFactory(team_name="Team Organizer", is_organizer=True)
    admin = UserFactory(team_name="Team Admin", is_staff=True)
    deactivated = UserFactory(team_name="Team Deactivated", is_active=False)

    feeders = [
        FeederPuzzleFactory(secret_answer=f"SECRET ANSWER {ascii_uppercase[i]}") for i in range(5)
    ]
    SecretMetaPuzzleFactory()
    SuperMetaPuzzleFactory(secret_answer="SUPER SECRET ANSWER")

    for user in (
        team1,
        team2,
        team3,
        tester,
        was_tester,
        supertester,
        organizer,
        admin,
        deactivated,
    ):
        # Teach team solves a feeder secret answer
        guess_submit(puzzle=feeders[0], user=user, guess_text=feeders[0].secret_answer)

    # Log in as Team 1, verify results are the same
    client.force_login(team1)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    leaderboard = soup.find("table", id="secret-leaderboard")
    assert "Team 1" in leaderboard.text
    assert "Team 2" in leaderboard.text
    assert "Team 3" in leaderboard.text
    assert "Team Test" not in leaderboard.text
    assert "Team WasTester" not in leaderboard.text
    assert "Team Supertester" not in leaderboard.text
    assert "Team Organizer" not in leaderboard.text
    assert "Team Admin" not in leaderboard.text
    assert "Team Deactivated" not in leaderboard.text


def test_secret_content_view_leaderboard_ranking(client, settings):
    """Ranking should be hidden or visible appropriately."""
    teams = [UserFactory(team_name=f"Team {i + 1}") for i in range(3)]
    feeders = [
        FeederPuzzleFactory(
            secret_answer=f"SECRET ANSWER {ascii_uppercase[i]}",
            available_at=timezone.now() + timezone.timedelta(days=i),
        )
        for i in range(7)
    ]
    secret_meta = SecretMetaPuzzleFactory()
    supermeta = SuperMetaPuzzleFactory(secret_answer="SUPER SECRET ANSWER")

    # Hunt is live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=1)

    for team in teams:
        # Team solves first 3 feeders
        for i in range(3):
            guess_submit(puzzle=feeders[i], user=team, guess_text=feeders[i].secret_answer)

    # Should not see ranks yet
    client.force_login(teams[0])
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    assert all(entry.key == -1 for entry in response.context["leaderboard_data_dict"].values())
    soup = BeautifulSoup(response.content, "html.parser")
    ranking_explainer = soup.find("p", class_="ranking-explainer")
    assert "???" in ranking_explainer.text
    assert "finale" not in ranking_explainer.text
    leaderboard = soup.find("table", id="secret-leaderboard")
    rows = leaderboard.find("tbody").find_all("tr")
    for row in rows:
        assert row.find("td", class_="rank").text.strip() == "?"

    # Team 1 solves all feeders, secret meta, supermeta secret, can see ranks
    for puzzle in feeders:
        guess_submit(puzzle=puzzle, user=teams[0], guess_text=puzzle.secret_answer)
    guess_submit(puzzle=secret_meta, user=teams[0], guess_text=secret_meta.answer)
    guess_submit(puzzle=supermeta, user=teams[0], guess_text=supermeta.secret_answer)

    client.force_login(teams[0])
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    assert all(entry.key != -1 for entry in response.context["leaderboard_data_dict"].values())
    soup = BeautifulSoup(response.content, "html.parser")
    ranking_explainer = soup.find("p", class_="ranking-explainer")
    assert "???" not in ranking_explainer.text
    assert "finale" in ranking_explainer.text
    leaderboard = soup.find("table", id="secret-leaderboard")
    rows = leaderboard.find("tbody").find_all("tr")
    for row in rows:
        assert row.find("td", class_="rank").text.strip() in ("1", "2", "3")

    # Team 2 solves solves supermeta secret but still can't see ranks
    guess_submit(puzzle=secret_meta, user=teams[1], guess_text=secret_meta.answer)
    guess_submit(puzzle=supermeta, user=teams[1], guess_text=supermeta.secret_answer)

    client.force_login(teams[1])
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    assert all(entry.key == -1 for entry in response.context["leaderboard_data_dict"].values())
    soup = BeautifulSoup(response.content, "html.parser")
    ranking_explainer = soup.find("p", class_="ranking-explainer")
    assert "???" in ranking_explainer.text
    assert "finale" not in ranking_explainer.text
    leaderboard = soup.find("table", id="secret-leaderboard")
    rows = leaderboard.find("tbody").find_all("tr")
    for row in rows:
        assert row.find("td", class_="rank").text.strip() == "?"

    # Now feeders are all available more than 1 day ago, Team 2 can see ranks
    for feeder in feeders:
        feeder.available_at = (
            timezone.now() - timezone.timedelta(days=1) - timezone.timedelta(seconds=1)
        )
        feeder.save()

    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    assert all(entry.key != -1 for entry in response.context["leaderboard_data_dict"].values())
    soup = BeautifulSoup(response.content, "html.parser")
    ranking_explainer = soup.find("p", class_="ranking-explainer")
    assert "???" not in ranking_explainer.text
    assert "finale" in ranking_explainer.text
    leaderboard = soup.find("table", id="secret-leaderboard")
    rows = leaderboard.find("tbody").find_all("tr")
    for row in rows:
        assert row.find("td", class_="rank").text.strip() in ("1", "2", "3")

    # Team 3 still can't see ranks
    client.force_login(teams[2])
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    assert all(entry.key == -1 for entry in response.context["leaderboard_data_dict"].values())
    soup = BeautifulSoup(response.content, "html.parser")
    ranking_explainer = soup.find("p", class_="ranking-explainer")
    assert "???" in ranking_explainer.text
    assert "finale" not in ranking_explainer.text
    leaderboard = soup.find("table", id="secret-leaderboard")
    rows = leaderboard.find("tbody").find_all("tr")
    for row in rows:
        assert row.find("td", class_="rank").text.strip() == "?"

    # Now hunt is ended, Team 3 can see ranks
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    assert all(entry.key != -1 for entry in response.context["leaderboard_data_dict"].values())
    soup = BeautifulSoup(response.content, "html.parser")
    ranking_explainer = soup.find("p", class_="ranking-explainer")
    assert "???" not in ranking_explainer.text
    assert "finale" in ranking_explainer.text
    leaderboard = soup.find("table", id="secret-leaderboard")
    rows = leaderboard.find("tbody").find_all("tr")
    for row in rows:
        assert row.find("td", class_="rank").text.strip() in ("1", "2", "3")


def test_secret_content_view_nonparticipant_sees_themselves(client, settings):
    """Non-participant users should see themselves on leaderboard."""

    team1 = UserFactory(team_name="Team 1")
    team2 = UserFactory(team_name="Team 2")
    team3 = UserFactory(team_name="Team 3")
    tester = UserFactory(team_name="Team Test", is_tester=True)
    supertester = UserFactory(team_name="Team Supertester", is_superuser=True)
    organizer = UserFactory(team_name="Team Organizer", is_organizer=True)
    admin = UserFactory(team_name="Team Admin", is_staff=True)

    feeders = [
        FeederPuzzleFactory(secret_answer=f"SECRET ANSWER {ascii_uppercase[i]}") for i in range(7)
    ]
    secret_meta = SecretMetaPuzzleFactory()
    super_meta = SuperMetaPuzzleFactory(secret_answer="SUPER SECRET ANSWER")

    # Nonparticipants have solved all feeders, secret meta, and supermeta secret
    # They should be able to see rankings
    for user in (tester, supertester, organizer, admin):
        for puzzle in feeders:
            guess_submit(puzzle=puzzle, user=user, guess_text=puzzle.secret_answer)
        guess_submit(puzzle=secret_meta, user=user, guess_text=secret_meta.answer)
        guess_submit(puzzle=super_meta, user=user, guess_text=super_meta.secret_answer)

    # Team 2 has solved 5 feeders
    for i in range(5):
        guess_submit(puzzle=feeders[i], user=team2, guess_text=feeders[i].secret_answer)
    # Team 3 has solved 4 feeders
    for i in range(4):
        guess_submit(puzzle=feeders[i], user=team3, guess_text=feeders[i].secret_answer)
    # Team 1 has solved 2 feeders
    for i in range(2):
        guess_submit(puzzle=feeders[i], user=team1, guess_text=feeders[i].secret_answer)

    # Nonparticipant should appear on leaderboard, but not affect rank
    for user in (tester, supertester, organizer, admin):
        client.force_login(user)
        response = client.get(reverse("secret_content"))
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        leaderboard = soup.find("table", id="secret-leaderboard")
        tbody = leaderboard.find("tbody")
        rows = tbody.find_all("tr")
        # Nonparticipant row
        rank, team_name = rows[0].find_all("td")[:2]
        assert user.team_name in team_name.text.strip()
        assert team_name.find("span", attrs={"data-is-tester": True})  # Shows invisible indicator
        assert rank.text.strip() == "–"
        # Team 2 row
        rank, team_name = rows[1].find_all("td")[:2]
        assert team_name.text.strip() == "Team 2"
        assert rank.text.strip() == "1"
        # Team 3 row
        rank, team_name = rows[2].find_all("td")[:2]
        assert team_name.text.strip() == "Team 3"
        assert rank.text.strip() == "2"
        # Team 1 row
        rank, team_name = rows[3].find_all("td")[:2]
        assert team_name.text.strip() == "Team 1"
        assert rank.text.strip() == "3"


def team_secret_content_view_leaderboard_highlight_own_team(client):
    team1 = UserFactory(team_name="Team 1")
    team2 = UserFactory(team_name="Team 2")
    team3 = UserFactory(team_name="Team 3")
    tester = UserFactory(team_name="Team Test", is_tester=True)

    for team in (team1, team2, team3, tester):
        client.force_login(team)
        response = client.get(reverse("secret_content"))
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        table = soup.find("table", id="secret-leaderboard")
        rows = table.find("tbody").find_all("tr")
        for row in rows:
            if int(row["data-user-id"]) == team.id:
                assert "<b>" in str(row)
                assert "This is you!" in str(row)
            else:
                assert "<b>" not in str(row)
                assert "This is you!" not in str(row)


def test_secret_content_view_past_tester_leaderboard(client):
    """Tester leaderboard appears and has the correct teams."""
    regular_team = UserFactory(team_name="Team Regular")
    past_tester1 = UserFactory(team_name="Team PastTester", was_tester=True)
    past_tester2 = UserFactory(team_name="Team PastTester2", was_tester=True)
    tester = UserFactory(team_name="Team Tester", is_tester=True)

    feeders = [
        FeederPuzzleFactory(secret_answer=f"SECRET ANSWER {ascii_uppercase[i]}") for i in range(3)
    ]
    SecretMetaPuzzleFactory()
    SuperMetaPuzzleFactory(secret_answer="SUPER SECRET ANSWER")

    for team in (regular_team, past_tester1, past_tester2, tester):
        # Each team solves a feeder secret answer
        guess_submit(puzzle=feeders[0], user=team, guess_text=feeders[0].secret_answer)

    client.force_login(regular_team)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    leaderboard = soup.find("table", id="tester-secret-leaderboard")
    assert leaderboard
    tbody = leaderboard.find("tbody")
    rows = tbody.find_all("tr")
    team_names = [row.find("td", class_="team-name").text.strip() for row in rows]
    assert regular_team.team_name not in team_names
    assert past_tester1.team_name in team_names
    assert past_tester2.team_name in team_names
    assert tester.team_name not in team_names


def test_secret_content_view_past_tester_leaderboard_testsolves(client):
    """Past tester leaderboard shows testsolves."""
    team = UserFactory(team_name="Team Regular")
    past_tester1 = UserFactory(team_name="Team PastTester", was_tester=True)
    past_tester2 = UserFactory(team_name="Team PastTester2", was_tester=True)

    feeders = [
        FeederPuzzleFactory(secret_answer=f"SECRET ANSWER {ascii_uppercase[i]}") for i in range(5)
    ]
    secret_meta = SecretMetaPuzzleFactory()
    supermeta = SuperMetaPuzzleFactory(secret_answer="SUPER SECRET ANSWER")

    for puzzle in [feeders[0], feeders[1]]:
        guess_submit(puzzle=puzzle, user=past_tester1, guess_text=puzzle.secret_answer)

    for puzzle in [feeders[0], feeders[2]]:
        TestsolveFactory(puzzle=puzzle, user=past_tester1)

    # Past tester 2 testsolved everything
    for puzzle in feeders + [secret_meta, supermeta]:
        TestsolveFactory(puzzle=puzzle, user=past_tester2)
    for puzzle in feeders:
        guess_submit(puzzle=puzzle, user=past_tester2, guess_text=puzzle.secret_answer)
    guess_submit(puzzle=secret_meta, user=past_tester2, guess_text=secret_meta.answer)
    guess_submit(puzzle=supermeta, user=past_tester2, guess_text=supermeta.secret_answer)

    # Team solves all feeders first, unlocks secret meta
    for puzzle in feeders:
        guess_submit(puzzle=puzzle, user=team, guess_text=puzzle.secret_answer)

    client.force_login(team)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    leaderboard = soup.find("table", id="tester-secret-leaderboard")

    def _simplify_cell_contents(cell):
        out = cell.decode_contents().strip()
        # Collapse multiple spaces/newlines to one space
        out = " ".join(out.split())
        return out

    past_tester1_row = leaderboard.find("tr", attrs={"data-user-id": str(past_tester1.id)})
    past_tester1_cells = past_tester1_row.find_all("td", attrs={"data-col-vis": True})
    past_tester1_cell_contents = [_simplify_cell_contents(cell) for cell in past_tester1_cells]
    # Expect: testsolve, solve, testsolve, none, none, ?
    assert len(past_tester1_cells) == 6
    assert past_tester1_cell_contents == [
        '<i class="bi bi-cloud"></i>',
        '<i class="bi bi-search"></i>',
        '<i class="bi bi-cloud"></i>',
        "",
        "",
        '<span class="has-text-grey">?</span>',
    ]

    past_tester2_row = leaderboard.find("tr", attrs={"data-user-id": str(past_tester2.id)})
    past_tester2_cells = past_tester2_row.find_all("td", attrs={"data-col-vis": True})
    past_tester2_cell_contents = [_simplify_cell_contents(cell) for cell in past_tester2_cells]
    # Expect: testsolve * 5, ?
    assert len(past_tester2_cells) == 6
    assert past_tester2_cell_contents == ['<i class="bi bi-cloud"></i>'] * 5 + [
        '<span class="has-text-grey">?</span>'
    ]

    # Now team solves secret meta
    guess_submit(puzzle=secret_meta, user=team, guess_text=secret_meta.answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    leaderboard = soup.find("table", id="tester-secret-leaderboard")

    past_tester1_row = leaderboard.find("tr", attrs={"data-user-id": str(past_tester1.id)})
    past_tester1_cells = past_tester1_row.find_all("td", attrs={"data-col-vis": True})
    past_tester1_cell_contents = [_simplify_cell_contents(cell) for cell in past_tester1_cells]
    # Expect: testsolve, solve, testsolve, none, none, none
    assert len(past_tester1_cells) == 6
    assert past_tester1_cell_contents == [
        '<i class="bi bi-cloud"></i>',
        '<i class="bi bi-search"></i>',
        '<i class="bi bi-cloud"></i>',
        "",
        "",
        "",
    ]

    past_tester2_row = leaderboard.find("tr", attrs={"data-user-id": str(past_tester2.id)})
    past_tester2_cells = past_tester2_row.find_all("td", attrs={"data-col-vis": True})
    past_tester2_cell_contents = [_simplify_cell_contents(cell) for cell in past_tester2_cells]
    # Expect: testsolve x 6
    assert len(past_tester2_cells) == 6
    assert past_tester2_cell_contents == ['<i class="bi bi-cloud"></i>'] * 6

    # Now team solves supermeta secret
    guess_submit(puzzle=supermeta, user=team, guess_text=supermeta.secret_answer)

    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    leaderboard = soup.find("table", id="tester-secret-leaderboard")

    past_tester1_row = leaderboard.find("tr", attrs={"data-user-id": str(past_tester1.id)})
    past_tester1_cells = past_tester1_row.find_all("td", attrs={"data-col-vis": True})
    past_tester1_cell_contents = [_simplify_cell_contents(cell) for cell in past_tester1_cells]
    # Expect: testsolve, solve, testsolve, none, none, none, none
    assert len(past_tester1_cells) == 7
    assert past_tester1_cell_contents == [
        '<i class="bi bi-cloud"></i>',
        '<i class="bi bi-search"></i>',
        '<i class="bi bi-cloud"></i>',
        "",
        "",
        "",
        "",
    ]

    past_tester2_row = leaderboard.find("tr", attrs={"data-user-id": str(past_tester2.id)})
    past_tester2_cells = past_tester2_row.find_all("td", attrs={"data-col-vis": True})
    past_tester2_cell_contents = [_simplify_cell_contents(cell) for cell in past_tester2_cells]
    # Expect: testsolve x 7
    assert len(past_tester2_cells) == 7
    assert past_tester2_cell_contents == ['<i class="bi bi-cloud"></i>'] * 7


def test_secret_content_view_leaderboard_hide_teams_only_hidden_solves(client):
    """Teams with only hidden solves should be excluded from leaderboard."""
    team_tryhard = UserFactory(team_name="Team Tryhard")
    team1 = UserFactory(team_name="Team 1")
    team2 = UserFactory(team_name="Team 2")
    team3 = UserFactory(team_name="Team 3")
    team4 = UserFactory(team_name="Team 4")
    team5 = UserFactory(team_name="Team 5")
    team_viewer = UserFactory(team_name="Team Viewer")
    past_tester1 = UserFactory(team_name="Team PastTester1", was_tester=True)
    past_tester2 = UserFactory(team_name="Team PastTester2", was_tester=True)
    past_tester3 = UserFactory(team_name="Team PastTester3", was_tester=True)
    past_tester4 = UserFactory(team_name="Team PastTester4", was_tester=True)
    past_tester5 = UserFactory(team_name="Team PastTester5", was_tester=True)
    past_tester_full = UserFactory(team_name="Team PastTesterFull", was_tester=True)

    feeders = [
        FeederPuzzleFactory(secret_answer=f"SECRET ANSWER {ascii_uppercase[i]}") for i in range(7)
    ]
    secret_meta = SecretMetaPuzzleFactory()
    supermeta = SuperMetaPuzzleFactory(secret_answer="SUPER SECRET ANSWER")

    # Team Tryhard and Team PastTesterFull have solved everything
    for puzzle in feeders:
        guess_submit(puzzle=puzzle, user=team_tryhard, guess_text=puzzle.secret_answer)
        guess_submit(puzzle=puzzle, user=past_tester_full, guess_text=puzzle.secret_answer)
    guess_submit(puzzle=secret_meta, user=team_tryhard, guess_text=secret_meta.answer)
    guess_submit(puzzle=supermeta, user=team_tryhard, guess_text=supermeta.secret_answer)
    guess_submit(puzzle=secret_meta, user=past_tester_full, guess_text=secret_meta.answer)
    guess_submit(puzzle=supermeta, user=past_tester_full, guess_text=supermeta.secret_answer)

    # Team 1 and Team PastTester1 has solved first three feeders
    for puzzle in feeders[:3]:
        guess_submit(puzzle=puzzle, user=team1, guess_text=puzzle.secret_answer)
        guess_submit(puzzle=puzzle, user=past_tester1, guess_text=puzzle.secret_answer)
    # Team 2 and Team PastTester2 have solved feeders 4-6
    for puzzle in feeders[3:6]:
        guess_submit(puzzle=puzzle, user=team2, guess_text=puzzle.secret_answer)
        guess_submit(puzzle=puzzle, user=past_tester2, guess_text=puzzle.secret_answer)
    # Team 3 and Team PastTester3 have solved only feeder 5-7
    for puzzle in feeders[4:]:
        guess_submit(puzzle=puzzle, user=team3, guess_text=puzzle.secret_answer)
        guess_submit(puzzle=puzzle, user=past_tester3, guess_text=puzzle.secret_answer)
    # Team 4 and Team PastTester4 have solved feeder 5-7 and secret meta and supermeta secret
    for puzzle in feeders[4:]:
        guess_submit(puzzle=puzzle, user=team4, guess_text=puzzle.secret_answer)
        guess_submit(puzzle=puzzle, user=past_tester4, guess_text=puzzle.secret_answer)
    guess_submit(puzzle=secret_meta, user=team4, guess_text=secret_meta.answer)
    guess_submit(puzzle=supermeta, user=team4, guess_text=supermeta.secret_answer)
    guess_submit(puzzle=secret_meta, user=past_tester4, guess_text=secret_meta.answer)
    guess_submit(puzzle=supermeta, user=past_tester4, guess_text=supermeta.secret_answer)
    # Team 5 and Team PastTester5 have only solved secret feeder 3
    guess_submit(puzzle=feeders[2], user=team5, guess_text=feeders[2].secret_answer)
    guess_submit(puzzle=feeders[2], user=past_tester5, guess_text=feeders[2].secret_answer)

    # Team Viewer solves first secret feeder only
    # Should only see Team Tryhard and Team 1 on leaderboard
    guess_submit(puzzle=feeders[0], user=team_viewer, guess_text=feeders[0].secret_answer)
    client.force_login(team_viewer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    assert team_tryhard.id in response.context["leaderboard_data_dict"]
    assert team1.id in response.context["leaderboard_data_dict"]
    assert team2.id not in response.context["leaderboard_data_dict"]
    assert team3.id not in response.context["leaderboard_data_dict"]
    assert team4.id not in response.context["leaderboard_data_dict"]
    assert team5.id not in response.context["leaderboard_data_dict"]
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find("table", id="secret-leaderboard")
    participant_row_ids = {int(row["data-user-id"]) for row in table.find("tbody").find_all("tr")}
    assert team_tryhard.id in participant_row_ids
    assert team1.id in participant_row_ids
    assert team2.id not in participant_row_ids
    assert team3.id not in participant_row_ids
    assert team4.id not in participant_row_ids
    assert team5.id not in participant_row_ids
    # Should only see Team PastTesterFull and Team PastTester1 on tester leaderboard
    assert past_tester_full.id in response.context["past_tester_leaderboard_data_dict"]
    assert past_tester1.id in response.context["past_tester_leaderboard_data_dict"]
    assert past_tester2.id not in response.context["past_tester_leaderboard_data_dict"]
    assert past_tester3.id not in response.context["past_tester_leaderboard_data_dict"]
    assert past_tester4.id not in response.context["past_tester_leaderboard_data_dict"]
    assert past_tester5.id not in response.context["past_tester_leaderboard_data_dict"]
    tester_table = soup.find("table", id="tester-secret-leaderboard")
    tester_row_ids = {
        int(row["data-user-id"]) for row in tester_table.find("tbody").find_all("tr")
    }
    assert past_tester_full.id in tester_row_ids
    assert past_tester1.id in tester_row_ids
    assert past_tester2.id not in tester_row_ids
    assert past_tester3.id not in tester_row_ids
    assert past_tester4.id not in tester_row_ids
    assert past_tester5.id not in tester_row_ids

    # Now Team Viewer solves secret feeder 4
    # Should additionally see Team 2 and Team PastTester2 on leaderboards
    # Also should additionally see Team 5 and Team PastTester5 since they have a hinted past solve
    guess_submit(puzzle=feeders[3], user=team_viewer, guess_text=feeders[3].secret_answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    assert team_tryhard.id in response.context["leaderboard_data_dict"]
    assert team1.id in response.context["leaderboard_data_dict"]
    assert team2.id in response.context["leaderboard_data_dict"]
    assert team3.id not in response.context["leaderboard_data_dict"]
    assert team4.id not in response.context["leaderboard_data_dict"]
    assert team5.id in response.context["leaderboard_data_dict"]
    soup = BeautifulSoup(response.content, "html.parser")
    # Participant leaderboard
    table = soup.find("table", id="secret-leaderboard")
    participant_row_ids = {int(row["data-user-id"]) for row in table.find("tbody").find_all("tr")}
    assert team_tryhard.id in participant_row_ids
    assert team1.id in participant_row_ids
    assert team2.id in participant_row_ids
    assert team3.id not in participant_row_ids
    assert team4.id not in participant_row_ids
    assert team5.id in participant_row_ids
    # Tester Leaderboard
    assert past_tester_full.id in response.context["past_tester_leaderboard_data_dict"]
    assert past_tester1.id in response.context["past_tester_leaderboard_data_dict"]
    assert past_tester2.id in response.context["past_tester_leaderboard_data_dict"]
    assert past_tester3.id not in response.context["past_tester_leaderboard_data_dict"]
    assert past_tester4.id not in response.context["past_tester_leaderboard_data_dict"]
    assert past_tester5.id in response.context["past_tester_leaderboard_data_dict"]
    tester_table = soup.find("table", id="tester-secret-leaderboard")
    tester_row_ids = {
        int(row["data-user-id"]) for row in tester_table.find("tbody").find_all("tr")
    }
    assert past_tester_full.id in tester_row_ids
    assert past_tester1.id in tester_row_ids
    assert past_tester2.id in tester_row_ids
    assert past_tester3.id not in tester_row_ids
    assert past_tester4.id not in tester_row_ids
    assert past_tester5.id in tester_row_ids

    # Now solves secret feeder 2, unlocks secret meta, can see Team 4 and Team PastTester4
    guess_submit(puzzle=feeders[1], user=team_viewer, guess_text=feeders[1].secret_answer)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    # Participant leaderboard
    assert team_tryhard.id in response.context["leaderboard_data_dict"]
    assert team1.id in response.context["leaderboard_data_dict"]
    assert team2.id in response.context["leaderboard_data_dict"]
    assert team3.id not in response.context["leaderboard_data_dict"]
    assert team4.id in response.context["leaderboard_data_dict"]
    assert team5.id in response.context["leaderboard_data_dict"]
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find("table", id="secret-leaderboard")
    participant_row_ids = {int(row["data-user-id"]) for row in table.find("tbody").find_all("tr")}
    assert team_tryhard.id in participant_row_ids
    assert team1.id in participant_row_ids
    assert team2.id in participant_row_ids
    assert team3.id not in participant_row_ids
    assert team4.id in participant_row_ids
    assert team5.id in participant_row_ids
    # Tester leaderboard
    assert past_tester_full.id in response.context["past_tester_leaderboard_data_dict"]
    assert past_tester1.id in response.context["past_tester_leaderboard_data_dict"]
    assert past_tester2.id in response.context["past_tester_leaderboard_data_dict"]
    assert past_tester3.id not in response.context["past_tester_leaderboard_data_dict"]
    assert past_tester4.id in response.context["past_tester_leaderboard_data_dict"]
    assert past_tester5.id in response.context["past_tester_leaderboard_data_dict"]
    tester_table = soup.find("table", id="tester-secret-leaderboard")
    tester_row_ids = {
        int(row["data-user-id"]) for row in tester_table.find("tbody").find_all("tr")
    }
    assert past_tester_full.id in tester_row_ids
    assert past_tester1.id in tester_row_ids
    assert past_tester2.id in tester_row_ids
    assert past_tester3.id not in tester_row_ids
    assert past_tester4.id in tester_row_ids
    assert past_tester5.id in tester_row_ids


def test_secret_content_view_dispatch(client, settings, mocker):
    """Test that secret content view dispatches correctly based on hunt state."""
    team = UserFactory(team_name="Team 1")
    secrets_mark_discovered(team)
    client.force_login(team)
    FeederPuzzleFactory(answer="ANSWER", secret_answer="SECRET ANSWER")
    SecretMetaPuzzleFactory(answer="SECRET META ANSWER")
    SuperMetaPuzzleFactory(answer="SUPER ANSWER", secret_answer="SUPER SECRET ANSWER")

    live_view_spy = mocker.spy(team_views, "_secret_content")
    post_hunt_view_spy = mocker.spy(team_views, "_secret_content_post_hunt")

    # Hunt is live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=1)

    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    assert live_view_spy.call_count == 1
    assert post_hunt_view_spy.call_count == 0

    live_view_spy.reset_mock()
    post_hunt_view_spy.reset_mock()

    # Hunt is over
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    assert live_view_spy.call_count == 0
    assert post_hunt_view_spy.call_count == 1


def test_secret_content_post_hunt_view_correct_puzzles(client, settings):
    """Post-hunt secret content view shows correct puzzles."""
    team = UserFactory(team_name="Team 1")
    secrets_mark_discovered(team)
    client.force_login(team)

    secret_feeders = [
        FeederPuzzleFactory(secret_answer=f"SECRET ANSWER {ascii_uppercase[i]}") for i in range(3)
    ]
    # Extra normal feeders, shouldn't show up
    _ = [
        FeederPuzzleFactory(available_at=timezone.now() + timezone.timedelta(days=i))
        for i in range(2)
    ]
    secret_meta = SecretMetaPuzzleFactory()
    supermeta = SuperMetaPuzzleFactory(secret_answer="SUPER SECRET ANSWER")

    # Hunt is over
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")

    # Check puzzle list
    puzzle_list_table = soup.find("table", id="puzzle-list")
    assert [row["data-row-vis"] for row in puzzle_list_table.find_all("tr")] == [
        puzzle.natural_key_slug for puzzle in secret_feeders + [secret_meta, supermeta]
    ]

    # Check leaderboard
    leaderboard = soup.find("table", id="secret-leaderboard")
    assert [
        header["data-col-vis"]
        for header in leaderboard.find_all("th", attrs={"data-col-vis": True})
    ] == [puzzle.natural_key_slug for puzzle in secret_feeders + [secret_meta, supermeta]]

    # Check testsolver leaderboard
    tester_leaderboard = soup.find("table", id="tester-secret-leaderboard")
    assert [
        header["data-col-vis"]
        for header in tester_leaderboard.find_all("th", attrs={"data-col-vis": True})
    ] == [puzzle.natural_key_slug for puzzle in secret_feeders + [secret_meta, supermeta]]


def test_secret_content_post_hunt_view_correct_teams(client, settings):
    """Post-hunt secret content view shows correct teams on leaderboard."""
    team1 = UserFactory(team_name="Team 1")
    team2 = UserFactory(team_name="Team 2")
    team3 = UserFactory(team_name="Team 3")
    tester = UserFactory(team_name="Team Test", is_tester=True)
    was_tester = UserFactory(team_name="Team WasTester", was_tester=True)
    supertester = UserFactory(team_name="Team Supertester", is_superuser=True)
    organizer = UserFactory(team_name="Team Organizer", is_organizer=True)
    admin = UserFactory(team_name="Team Admin", is_staff=True)
    deactivated = UserFactory(team_name="Team Deactivated", is_active=False)

    secret_feeders = [
        FeederPuzzleFactory(secret_answer=f"SECRET ANSWER {ascii_uppercase[i]}") for i in range(3)
    ]
    SecretMetaPuzzleFactory()
    SuperMetaPuzzleFactory(secret_answer="SUPER SECRET ANSWER")

    for team in (
        team1,
        team2,
        team3,
        tester,
        was_tester,
        supertester,
        organizer,
        admin,
        deactivated,
    ):
        # Each team solves a feeder secret answer
        guess_submit(
            puzzle=secret_feeders[0], user=team, guess_text=secret_feeders[0].secret_answer
        )

    # Hunt is over
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    client.force_login(team1)
    response = client.get(reverse("secret_content"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")

    # Check participant leaderboard
    leaderboard = soup.find("table", id="secret-leaderboard")
    tbody = leaderboard.find("tbody")
    rows = tbody.find_all("tr")
    assert {row["data-user-id"] for row in rows} == {
        str(team.id) for team in (team1, team2, team3)
    }

    # Check tester leaderboard
    tester_leaderboard = soup.find("table", id="tester-secret-leaderboard")
    tester_tbody = tester_leaderboard.find("tbody")
    tester_rows = tester_tbody.find_all("tr")
    assert {row["data-user-id"] for row in tester_rows} == {str(was_tester.id)}
