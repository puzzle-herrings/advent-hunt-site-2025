from bs4 import BeautifulSoup
from django.urls import reverse
from django.utils import timezone
import pytest

from huntsite.puzzles.factories import (
    FeederPuzzleFactory,
    MetaPuzzleFactory,
    SecretMetaPuzzleFactory,
    SuperMetaPuzzleFactory,
    TestsolveFactory,
)
from huntsite.puzzles.services import guess_submit, supermeta_unlock
from huntsite.users.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_team_list_view_teams_count(client):
    """Team count should be accurate on leaderboard."""
    for i in range(3):
        UserFactory(team_name=f"Team {i + 1}")

    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")

    team_count_p = soup.find("p", id="team-count")
    assert "3" in team_count_p.text

    # Add non-participants, verify count is unchanged
    tester = UserFactory(team_name="Team Tester", is_tester=True)
    supertester = UserFactory(team_name="Team Supertester", is_superuser=True)
    admin = UserFactory(team_name="Team Admin", is_staff=True, is_superuser=True)
    organizer = UserFactory(team_name="Team Organizer", is_staff=True)
    UserFactory(team_name="Team Deactivated", is_active=False)

    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    team_count_p = soup.find("p", id="team-count")
    assert "3" in team_count_p.text

    # Add a new normal user, verify count increments
    new_user = UserFactory(team_name="Team New")
    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    team_count_p = soup.find("p", id="team-count")
    assert "4" in team_count_p.text

    # Login as new user and verify count is same
    client.force_login(new_user)
    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    team_count_p = soup.find("p", id="team-count")
    assert "4" in team_count_p.text

    # Login as nonparticipants and verify count is same
    for user in (tester, supertester, admin, organizer):
        client.force_login(user)
        response = client.get(reverse("team_list"))
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        team_count_p = soup.find("p", id="team-count")
        assert "4" in team_count_p.text


def test_team_list_view_correct_teams(client):
    """Privileged users shouldn't show up on leaderboard."""
    team1 = UserFactory(team_name="Team 1")
    UserFactory(team_name="Team 2")
    UserFactory(team_name="Team 3")
    UserFactory(team_name="Team Test", is_tester=True)
    UserFactory(team_name="Team Supertester", is_superuser=True)
    UserFactory(team_name="Team Organizer", is_organizer=True)
    UserFactory(team_name="Team Admin", is_staff=True)
    UserFactory(team_name="Team Deactivated", is_active=False)

    # View as anonymous user
    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    leaderboard = soup.find("table", id="leaderboard")
    assert "Team 1" in leaderboard.text
    assert "Team 2" in leaderboard.text
    assert "Team 3" in leaderboard.text
    assert "Team Test" not in leaderboard.text
    assert "Team Supertester" not in leaderboard.text
    assert "Team Organizer" not in leaderboard.text
    assert "Team Admin" not in leaderboard.text
    assert "Team Deactivated" not in leaderboard.text

    # Log in as Team 1, verify results are the same
    client.force_login(team1)
    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    leaderboard = soup.find("table", id="leaderboard")
    assert "Team 1" in leaderboard.text
    assert "Team 2" in leaderboard.text
    assert "Team 3" in leaderboard.text
    assert "Team Test" not in leaderboard.text
    assert "Team Supertester" not in leaderboard.text
    assert "Team Organizer" not in leaderboard.text
    assert "Team Admin" not in leaderboard.text
    assert "Team Deactivated" not in leaderboard.text


def test_team_list_view_nonparticipant_sees_themselves(client):
    """Non-participant users should see themselves on leaderboard."""
    team1 = UserFactory(team_name="Team 1")
    team2 = UserFactory(team_name="Team 2")
    team3 = UserFactory(team_name="Team 3")
    tester = UserFactory(team_name="Team Test", is_tester=True)
    supertester = UserFactory(team_name="Team Supertester", is_superuser=True)
    organizer = UserFactory(team_name="Team Organizer", is_organizer=True)
    admin = UserFactory(team_name="Team Admin", is_staff=True)

    feeders = [FeederPuzzleFactory() for _ in range(5)]
    MetaPuzzleFactory()
    SuperMetaPuzzleFactory()

    # Team 2 has solved 5 feeders
    for i in range(5):
        guess_submit(puzzle=feeders[i], user=team2, guess_text=feeders[i].answer)
    # Team 3 has solved 4 feeders
    for i in range(4):
        guess_submit(puzzle=feeders[i], user=team3, guess_text=feeders[i].answer)
    # Nonparticipants have solved 3 feeders
    for i in range(3):
        for user in (tester, supertester, organizer, admin):
            guess_submit(puzzle=feeders[i], user=user, guess_text=feeders[i].answer)
    # Team 1 has solved 2 feeders
    for i in range(2):
        guess_submit(puzzle=feeders[i], user=team1, guess_text=feeders[i].answer)

    # Nonparticipant should appear on leaderboard, but not affect rank
    for user in (tester, supertester, organizer, admin):
        client.force_login(user)
        response = client.get(reverse("team_list"))
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        leaderboard = soup.find("table", id="leaderboard")
        tbody = leaderboard.find("tbody")
        rows = tbody.find_all("tr")
        # Team 2 row
        rank, team_name = rows[0].find_all("td")[:2]
        assert team_name.text.strip() == "Team 2"
        assert rank.text.strip() == "1"
        # Team 3 row
        rank, team_name = rows[1].find_all("td")[:2]
        assert team_name.text.strip() == "Team 3"
        assert rank.text.strip() == "2"
        # Nonparticipant row
        rank, team_name = rows[2].find_all("td")[:2]
        assert user.team_name in team_name.text.strip()
        assert team_name.find("span", attrs={"data-is-tester": True})  # Shows invisible indicator
        assert rank.text.strip() == "–"
        # Team 1 row
        rank, team_name = rows[3].find_all("td")[:2]
        assert team_name.text.strip() == "Team 1"
        assert rank.text.strip() == "3"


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
    team = UserFactory(team_name="Team 1")
    meta = MetaPuzzleFactory(icon="🦉")
    supermeta = SuperMetaPuzzleFactory(icon="🦅")

    # Prehunt state
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    header = soup.find("table", id="leaderboard").find("thead").find("tr")
    assert "🦉" not in header.text
    assert meta.symbol_spoilerfree in header.text
    assert "🦅" not in header.text
    assert supermeta.symbol_spoilerfree in header.text

    # Hunt live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    header = soup.find("table", id="leaderboard").find("thead").find("tr")
    assert "🦉" in header.text
    assert meta.symbol_spoilerfree not in header.text
    # Supermeta icon should still be hidden
    assert "🦅" not in header.text
    assert supermeta.symbol_spoilerfree in header.text

    # Log in as a user
    client.force_login(team)
    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    header = soup.find("table", id="leaderboard").find("thead").find("tr")
    assert "🦉" in header.text
    assert meta.symbol_spoilerfree not in header.text
    # Still should not show supermeta icon
    assert "🦅" not in header.text
    assert supermeta.symbol_spoilerfree in header.text

    # Now user unlocks supermeta
    supermeta_unlock(team)
    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    header = soup.find("table", id="leaderboard").find("thead").find("tr")
    assert "🦉" in header.text
    assert meta.symbol_spoilerfree not in header.text
    # Now user sees supermeta icon
    assert "🦅" in header.text
    assert supermeta.symbol_spoilerfree not in header.text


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


def test_team_list_view_achievements(client):
    team1 = UserFactory(team_name="Team 1")
    team2 = UserFactory(team_name="Team 2")
    team3 = UserFactory(team_name="Team 3")

    for _ in range(5):
        FeederPuzzleFactory()
    for _ in range(4):
        MetaPuzzleFactory()
    SuperMetaPuzzleFactory()

    # Team 1 has no achievements
    # Team 2 has solved supermeta
    team2.puzzle_state.has_supermeta_solved = True
    team2.puzzle_state.save()
    # Team 3 has all achievements
    team3.puzzle_state.has_supermeta_solved = True
    team3.puzzle_state.has_supermeta_secret_solved = True
    team3.puzzle_state.save()

    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    table = soup.find("table", id="leaderboard")
    rows = table.find("tbody").find_all("tr")
    for row in rows:
        user_id = int(row["data-user-id"])
        if user_id == team1.id:
            # No achievements
            assert 'class="achievement"' not in str(row)
        elif user_id == team2.id:
            # One achievement
            assert str(row).count('class="achievement"') == 1
        elif user_id == team3.id:
            # All achievements
            assert str(row).count('class="achievement"') == 2

    # Secret achievement tooltips should be ??? for anonymous users
    star_spans = list(
        soup.find_all("span", class_="achievement", attrs={"data-achievement": "star"})
    )
    assert len(star_spans) > 0
    for span in star_spans:
        assert "secret" not in span["aria-label"]
        assert "???" in span["aria-label"]

    # Now log in as a registered user, still should be ???
    viewer = UserFactory(team_name="Viewer")
    client.force_login(viewer)
    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    star_spans = list(
        soup.find_all("span", class_="achievement", attrs={"data-achievement": "star"})
    )
    assert len(star_spans) > 0
    for span in star_spans:
        assert "secret" not in span["aria-label"]
        assert "???" in span["aria-label"]

    # Now viewer solves supermeta secret
    viewer.puzzle_state.has_supermeta_secret_solved = True
    viewer.puzzle_state.save()
    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    star_spans = list(
        soup.find_all("span", class_="achievement", attrs={"data-achievement": "star"})
    )
    assert len(star_spans) > 0
    for span in star_spans:
        assert "secret" in span["aria-label"]
        assert "???" not in span["aria-label"]


def test_team_list_view_past_tester_leaderboard_visibility(client, settings):
    """Past tester leaderboard tab should only be visible when hunt is live."""
    UserFactory(team_name="Team 1")
    tester = UserFactory(team_name="Team Tester", was_tester=True)

    # Prehunt state
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find("div", class_="leaderboard-tabs")
    assert not soup.find("div", class_="tester-leaderboard-container")

    # Hunt live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find("div", class_="leaderboard-tabs")
    tester_leaderboard = soup.find("div", class_="tester-leaderboard-container")
    assert tester_leaderboard
    assert tester.team_name in tester_leaderboard.text


def test_team_list_view_past_tester_leaderboard(client, settings):
    """Past tester leaderboard should show only past testers."""
    team = UserFactory(team_name="Team 1")
    tester = UserFactory(team_name="Team Current Tester", is_tester=True, was_tester=True)
    past_tester1 = UserFactory(team_name="Team Tester 1", was_tester=True)
    past_tester2 = UserFactory(team_name="Team Tester 2", was_tester=True)
    past_tester3 = UserFactory(team_name="Team Tester 3", was_tester=True)

    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)

    feeders = [FeederPuzzleFactory() for _ in range(4)]
    metas = [MetaPuzzleFactory() for _ in range(4)]
    supermeta = SuperMetaPuzzleFactory()

    TestsolveFactory(puzzle=feeders[0], user=past_tester1)
    TestsolveFactory(puzzle=feeders[2], user=past_tester1)
    guess_submit(puzzle=feeders[0], user=past_tester1, guess_text=feeders[0].answer)
    guess_submit(puzzle=feeders[1], user=past_tester1, guess_text=feeders[1].answer)
    guess_submit(puzzle=feeders[2], user=past_tester1, guess_text=feeders[2].answer)
    guess_submit(puzzle=metas[0], user=past_tester1, guess_text=metas[0].answer)
    TestsolveFactory(puzzle=feeders[1], user=past_tester2)
    TestsolveFactory(puzzle=feeders[3], user=past_tester2)
    for puzzle in feeders + metas + [supermeta]:
        TestsolveFactory(puzzle=puzzle, user=past_tester3)
        guess_submit(puzzle=puzzle, user=past_tester3, guess_text=puzzle.answer)

    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    tester_leaderboard = soup.find("div", class_="tester-leaderboard-container")
    assert tester_leaderboard
    assert team.team_name not in tester_leaderboard.text
    assert tester.team_name not in tester_leaderboard.text
    assert past_tester1.team_name in tester_leaderboard.text
    assert past_tester2.team_name in tester_leaderboard.text
    assert past_tester3.team_name in tester_leaderboard.text

    def _simplify_cell_contents(cell):
        out = cell.decode_contents().strip()
        # Collapse multiple spaces/newlines to one space
        out = " ".join(out.split())
        return out

    past_tester1_row = tester_leaderboard.find("tr", attrs={"data-user-id": str(past_tester1.id)})
    past_tester1_cells = past_tester1_row.find_all("td")
    past_tester1_cell_contents = [_simplify_cell_contents(cell) for cell in past_tester1_cells]
    assert past_tester1.team_name in past_tester1_cell_contents[0]
    assert past_tester1_cell_contents[1:] == [
        '<i class="bi bi-cloud"></i>',  # Tested and solved
        "❆",  # Solved
        '<i class="bi bi-cloud"></i>',  # Tested and solved
        "",  # Not tested nor solved
        "1",  # Not tested any metas, solved 1 meta
        "",  # Not tested nor solved supermeta
    ]

    past_tester2_row = tester_leaderboard.find("tr", attrs={"data-user-id": str(past_tester2.id)})
    past_tester2_cells = past_tester2_row.find_all("td")
    past_tester2_cell_contents = [_simplify_cell_contents(cell) for cell in past_tester2_cells]
    assert past_tester2.team_name in past_tester2_cell_contents[0]
    assert past_tester2_cell_contents[1:] == [
        "",  # Not tested nor solved
        '<i class="bi bi-cloud"></i>',  # Tested but not solved
        "",  # Not tested nor solved
        '<i class="bi bi-cloud"></i>',  # Tested but not solved
        "",  # Not tested and not solved any metas
        "",  # Not tested nor solved supermeta
    ]

    past_tester3_row = tester_leaderboard.find("tr", attrs={"data-user-id": str(past_tester3.id)})
    past_tester3_cells = past_tester3_row.find_all("td")
    past_tester3_cell_contents = [_simplify_cell_contents(cell) for cell in past_tester3_cells]
    assert past_tester3.team_name in past_tester3_cell_contents[0]
    assert past_tester3_cell_contents[1:] == [
        '<i class="bi bi-cloud"></i>',  # Tested and solved
        '<i class="bi bi-cloud"></i>',  # Tested and solved
        '<i class="bi bi-cloud"></i>',  # Tested and solved
        '<i class="bi bi-cloud"></i>',  # Tested and solved
        '4 (4×<i class="bi bi-cloud"></i>)',  # Tested and solved all metas
        '<i class="bi bi-cloud"></i>',  # Tested and solved supermeta
    ]


def test_team_list_view_past_tester_achievements(client, settings):
    """Past tester achievements should show correctly on tester leaderboard."""
    tester1 = UserFactory(team_name="Team Tester 1", was_tester=True)
    tester2 = UserFactory(team_name="Team Tester 2", was_tester=True)

    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)

    supermeta = SuperMetaPuzzleFactory()

    # Both testers have solved supermeta and supermeta secret
    tester1.puzzle_state.has_supermeta_solved = True
    tester1.puzzle_state.has_supermeta_secret_solved = True
    tester1.puzzle_state.save()
    tester2.puzzle_state.has_supermeta_solved = True
    tester2.puzzle_state.has_supermeta_secret_solved = True
    tester2.puzzle_state.save()

    # tester2 has testsolved supermeta
    TestsolveFactory(puzzle=supermeta, user=tester2)

    response = client.get(reverse("team_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    tester_leaderboard = soup.find("div", class_="tester-leaderboard-container")
    assert tester_leaderboard

    # tester1 should have both achievements
    tester1_row = tester_leaderboard.find("tr", attrs={"data-user-id": str(tester1.id)})
    tester1_achievements = tester1_row.find_all("span", class_="achievement")
    assert len(tester1_achievements) == 2

    # tester2 should not have any achievements since they already have testsolved supermeta
    tester2_row = tester_leaderboard.find("tr", attrs={"data-user-id": str(tester2.id)})
    tester2_achievements = tester2_row.find_all("span", class_="achievement")
    assert len(tester2_achievements) == 0
