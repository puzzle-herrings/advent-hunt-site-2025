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
from huntsite.puzzles.services import guess_submit
from huntsite.users.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_team_list_view_correct_teams(client):
    """Privileged users shouldn't show up on leaderboard."""
    UserFactory(team_name="Team 1")
    UserFactory(team_name="Team 2")
    UserFactory(team_name="Team 3")
    tester = UserFactory(team_name="Team Test", is_tester=True)
    UserFactory(team_name="Team Admin", is_staff=True)
    UserFactory(team_name="Team Deactivated", is_active=False)

    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    assert "Team 1" in response.content.decode()
    assert "Team 2" in response.content.decode()
    assert "Team 3" in response.content.decode()
    assert "Team Test" not in response.content.decode()
    assert "Team Admin" not in response.content.decode()
    assert "Team Deactivated" not in response.content.decode()

    soup = BeautifulSoup(response.content, "html.parser")

    team_count_p = soup.find("p", id="team-count")
    assert "3" in team_count_p.text

    # Now login as Team Test, verify that they show up but others still don't
    client.force_login(tester)
    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    assert "Team 1" in response.content.decode()
    assert "Team 2" in response.content.decode()
    assert "Team 3" in response.content.decode()
    assert "Team Test" in response.content.decode()
    assert "Team Admin" not in response.content.decode()
    assert "Team Deactivated" not in response.content.decode()


def test_team_list_view_meta_columns(client, settings):
    for _ in range(4):
        FeederPuzzleFactory()
    for _ in range(3):
        MetaPuzzleFactory()
    SuperMetaPuzzleFactory()

    for _ in range(5):
        UserFactory(team_name=f"Team {_ + 1}")

    # Prehunt state
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)

    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    header = soup.find("table", id="leaderboard").find("thead")
    header_cols = header.find_all("th")
    expected_col_count = 11  # Rank, Team, Dailies, 4 x Feeders, 3 x Metas, Supermeta
    assert len(header_cols) == expected_col_count
    body = soup.find("table", id="leaderboard").find("tbody")
    for row in body.find_all("tr"):
        cols = row.find_all("td")
        assert len(cols) == expected_col_count

    # Hunt live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    header = soup.find("table", id="leaderboard").find("thead")
    header_cols = header.find_all("th")
    expected_col_count = 9  # Rank, Team, Dailies, 4 x Feeders, Metas, Supermeta
    assert len(header_cols) == expected_col_count
    body = soup.find("table", id="leaderboard").find("tbody")
    for row in body.find_all("tr"):
        cols = row.find_all("td")
        assert len(cols) == expected_col_count

    # Hunt ended
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)
    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    header = soup.find("table", id="leaderboard").find("thead")
    header_cols = header.find_all("th")
    expected_col_count = 11  # Rank, Team, Dailies, 4 x Feeders, 3 x Metas, Supermeta
    assert len(header_cols) == expected_col_count
    body = soup.find("table", id="leaderboard").find("tbody")
    for row in body.find_all("tr"):
        cols = row.find_all("td")
        assert len(cols) == expected_col_count


def test_team_list_view_expected_solves(client):
    """Test for correct solves and rankings on leaderboard."""
    team1 = UserFactory(team_name="Team 1")
    team2 = UserFactory(team_name="Team 2")
    team3 = UserFactory(team_name="Team 3")

    puzzle1 = FeederPuzzleFactory()
    puzzle2 = FeederPuzzleFactory()
    puzzle3 = FeederPuzzleFactory()
    meta1 = MetaPuzzleFactory()
    meta2 = MetaPuzzleFactory()
    secret_meta = SecretMetaPuzzleFactory()
    supermeta = SuperMetaPuzzleFactory()

    guess_submit(puzzle=puzzle2, user=team1, guess_text=puzzle2.answer)
    guess_submit(puzzle=meta1, user=team1, guess_text=meta1.answer)
    guess_submit(puzzle=secret_meta, user=team1, guess_text=secret_meta.answer)
    guess_submit(puzzle=supermeta, user=team1, guess_text=supermeta.answer)

    guess_submit(puzzle=puzzle2, user=team2, guess_text=puzzle2.answer)
    guess_submit(puzzle=puzzle3, user=team2, guess_text=puzzle3.answer)
    guess_submit(puzzle=meta1, user=team2, guess_text=meta1.answer)
    guess_submit(puzzle=meta2, user=team2, guess_text=meta2.answer)

    guess_submit(puzzle=puzzle1, user=team3, guess_text="WRONG ANSWER" + puzzle1.answer)

    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    context = response.context
    assert len(context["feeders"]) == 3
    assert len(context["metas"]) == 2
    assert context["supermeta"] == supermeta

    leaderboard_data = context["leaderboard_data"]
    assert len(leaderboard_data) == 3

    assert leaderboard_data[0].team == team1
    assert leaderboard_data[0].solved_ids == [puzzle2.id, meta1.id, supermeta.id]
    assert leaderboard_data[0].rank == 1

    assert leaderboard_data[1].team == team2
    assert leaderboard_data[1].solved_ids == [puzzle2.id, puzzle3.id, meta1.id, meta2.id]
    assert leaderboard_data[1].rank == 2

    assert leaderboard_data[2].team == team3
    assert leaderboard_data[2].solved_ids == []
    assert leaderboard_data[2].rank == 3


def test_team_list_view_tiebreak(client):
    """Test that teams with the same solves are sorted randomly, but self is always first."""
    team1 = UserFactory(team_name="Team 1")
    team2 = UserFactory(team_name="Team 2")
    team3 = UserFactory(team_name="Team 3")

    puzzle = FeederPuzzleFactory()
    for team in (team1, team2, team3):
        guess_submit(puzzle=puzzle, user=team, guess_text=puzzle.answer)

    client.force_login(team3)
    outcomes = set()
    for _ in range(30):
        response = client.get(reverse("team_list"))
        assert response.status_code == 200
        context = response.context
        leaderboard_data = context["leaderboard_data"]
        assert len(leaderboard_data) == 3
        outcomes.add(tuple(entry.team for entry in leaderboard_data))
    assert outcomes == {
        (team3, team2, team1),
        (team3, team1, team2),
    }


def test_team_list_view_spoilerfree(client, settings):
    """Meta and supermeta icons should not be displayed if in Prehunt state."""
    UserFactory(team_name="Team 1")
    MetaPuzzleFactory(icon="🦉")
    SuperMetaPuzzleFactory(icon="🦅")

    # Prehunt state
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    header = soup.find("table", id="leaderboard").find("thead").find("tr")
    assert "🦉" not in header.text
    assert "🦅" not in header.text

    # Hunt live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    header = soup.find("table", id="leaderboard").find("thead").find("tr")
    assert "🦉" in header.text
    assert "🦅" in header.text


def team_list_view_leaderboard_highlight_own_team(client):
    team1 = UserFactory(team_name="Team 1")
    team2 = UserFactory(team_name="Team 2")
    team3 = UserFactory(team_name="Team 3")
    tester = UserFactory(team_name="Team Test", is_tester=True)

    for team in (team1, team2, team3, tester):
        client.force_login(team)
        response = client.get(reverse("team_list"))
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        table = soup.find("table", id="leaderboard")
        rows = table.find("tbody").find_all("tr")
        for row in rows:
            if int(row["data-user-id"]) == team.id:
                assert "<b>" in str(row)
                assert "This is you!" in str(row)
            else:
                assert "<b>" not in str(row)
                assert "This is you!" not in str(row)
