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
from huntsite.puzzles.services import guess_submit, secrets_mark_discovered, supermeta_unlock
from huntsite.users.factories import FlairFactory, UserFactory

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
    assert context["puzzles"].count() == 6
    assert secret_meta not in context["puzzles"]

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


def test_team_detail_view(client):
    team = UserFactory(team_name="Team 1")
    other_team = UserFactory(team_name="Team 2")

    ## View as anonymous
    response = client.get(reverse("team_detail", args=[team.pk]), user=team)
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert team.team_name in soup.find("section").text
    assert other_team.team_name not in soup.find("section").text

    response = client.get(reverse("team_detail", args=[other_team.pk]), user=team)
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert team.team_name not in soup.find("section").text
    assert other_team.team_name in soup.find("section").text

    ## Log in as team
    client.force_login(team)

    response = client.get(reverse("team_detail", args=[team.pk]), user=team)
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert team.team_name in soup.find("section").text
    assert "Your team's profile" in soup.find("section").text
    assert "Manage your account" in soup.find("section").text
    assert other_team.team_name not in soup.find("section").text

    response = client.get(reverse("team_detail", args=[other_team.pk]), user=team)
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert team.team_name not in soup.find("section").text
    assert other_team.team_name in soup.find("section").text

    ## Solve a puzzle
    puzzle1 = FeederPuzzleFactory()
    puzzle2 = FeederPuzzleFactory()

    guess_submit(puzzle=puzzle1, user=team, guess_text=puzzle1.answer)

    response = client.get(reverse("team_detail", args=[team.pk]), user=team)
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert puzzle1.title in soup.find("section").text
    assert puzzle2.title not in soup.find("section").text

    response = client.get(reverse("team_detail", args=[other_team.pk]), user=team)
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert puzzle1.title not in soup.find("section").text
    assert puzzle2.title not in soup.find("section").text


def test_team_detail_flair(client):
    team = UserFactory(team_name="Team 1")
    FlairFactory(icon="🎁", label="Kickstarter backer", users=[team])

    response = client.get(reverse("team_detail", args=[team.pk]))
    assert response.status_code == 200
    assert "🎁" in response.content.decode()
    assert "Kickstarter backer" in response.content.decode()


def test_team_view_nonexistent(client):
    """Test that a nonexistent team returns a 404 (and not a server error)."""
    response = client.get(reverse("team_detail", args=[999]))
    assert response.status_code == 404
    assert "Not Found" in response.content.decode()


def test_team_view_privileged(client):
    """Test that only organizers can view all team profiles."""

    user1 = UserFactory(team_name="Team 1")
    user2 = UserFactory(team_name="Team 2")
    tester = UserFactory(team_name="Team Test", is_tester=True)
    organizer = UserFactory(team_name="Team Organizer", is_organizer=True)
    admin = UserFactory(team_name="Team Admin", is_staff=True)
    deactivated = UserFactory(team_name="Team Deactivated", is_active=False)

    # anonymous user can only view nonprivileged teams profiles
    for team in (user1, user2):
        response = client.get(reverse("team_detail", args=[team.pk]))
        assert response.status_code == 200
        assert team.team_name in response.content.decode()
    for team in (tester, organizer, admin, deactivated):
        response = client.get(reverse("team_detail", args=[team.pk]))
        assert response.status_code == 404
        assert "Not Found" in response.content.decode()

    # regular user can only view nonprivileged teams profiles
    client.force_login(user1)
    for team in (user1, user2):
        response = client.get(reverse("team_detail", args=[team.pk]))
        assert response.status_code == 200
        assert team.team_name in response.content.decode()
    for team in (tester, organizer, admin, deactivated):
        response = client.get(reverse("team_detail", args=[team.pk]))
        assert response.status_code == 404
        assert "Not Found" in response.content.decode()

    # tester can view nonprivileged and own profile
    client.force_login(tester)
    for team in (user1, user2, tester):
        response = client.get(reverse("team_detail", args=[team.pk]))
        assert response.status_code == 200
        assert team.team_name in response.content.decode()
    for team in (organizer, admin, deactivated):
        response = client.get(reverse("team_detail", args=[team.pk]))
        assert response.status_code == 404
        assert "Not Found" in response.content.decode()

    # organizer can view all profiles
    client.force_login(organizer)
    for team in (user1, user2, tester, organizer, admin, deactivated):
        response = client.get(reverse("team_detail", args=[team.pk]))
        assert response.status_code == 200
        assert team.team_name in response.content.decode()


def test_team_view_secret_solves(client):
    """Viewing a team profile should only show secret solves if viewer is allowed to see them."""
    puzzle1 = FeederPuzzleFactory(answer="ANSWER A", secret_answer="SECRET ANSWER")
    puzzle2 = FeederPuzzleFactory(answer="ANSWER B")
    puzzle3 = FeederPuzzleFactory(answer="ANSWER C", secret_answer="ANOTHER SECRET ANSWER")
    meta = MetaPuzzleFactory(answer="META ANSWER")
    secret_meta = SecretMetaPuzzleFactory(answer="SECRET META ANSWER")
    supermeta = SuperMetaPuzzleFactory(answer="SUPER ANSWER", secret_answer="SUPER SECRET ANSWER")

    team = UserFactory(team_name="Team Inspected")
    viewer = UserFactory(team_name="Team Viewer")
    organizer = UserFactory(team_name="Team Organizer", is_organizer=True)

    # Team Inspected has solved everything
    for puzzle in (puzzle1, puzzle2, puzzle3, meta, secret_meta, supermeta):
        guess_submit(puzzle=puzzle, user=team, guess_text=puzzle.answer)
        if puzzle.secret_answer:
            guess_submit(puzzle=puzzle, user=team, guess_text=puzzle.secret_answer)

    # Anonymous inspects Team Inspected
    response = client.get(reverse("team_detail", args=[team.pk]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    # Expects to see only non-secret solves
    for puzzle in (puzzle1, puzzle2, puzzle3, meta, supermeta):
        assert soup.find(id=f"solve-{puzzle.natural_key_slug}")
    for puzzle in (puzzle1, puzzle3, supermeta):
        assert not soup.find(id=f"solve-secret-{puzzle.natural_key_slug}")
    assert not soup.find(id=f"solve-{secret_meta.natural_key_slug}")

    # Team Inspected inspects self and can see everything
    client.force_login(team)
    response = client.get(reverse("team_detail", args=[team.pk]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    # Expects to see all solves
    for puzzle in (puzzle1, puzzle2, puzzle3, meta, secret_meta, supermeta):
        assert soup.find(id=f"solve-{puzzle.natural_key_slug}")
        if puzzle.secret_answer:
            assert soup.find(id=f"solve-secret-{puzzle.natural_key_slug}")

    # Organizer can also see everything
    client.force_login(organizer)
    response = client.get(reverse("team_detail", args=[team.pk]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    # Expects to see all solves
    for puzzle in (puzzle1, puzzle2, puzzle3, meta, secret_meta, supermeta):
        assert soup.find(id=f"solve-{puzzle.natural_key_slug}")
        if puzzle.secret_answer:
            assert soup.find(id=f"solve-secret-{puzzle.natural_key_slug}")

    # Viewer inspects Team Inspected
    client.force_login(viewer)
    response = client.get(reverse("team_detail", args=[team.pk]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    # Expects to see only non-secret solves
    for puzzle in (puzzle1, puzzle2, puzzle3, meta, supermeta):
        assert soup.find(id=f"solve-{puzzle.natural_key_slug}")
    for puzzle in (puzzle1, puzzle3, supermeta):
        assert not soup.find(id=f"solve-secret-{puzzle.natural_key_slug}")
    assert not soup.find(id=f"solve-{secret_meta.natural_key_slug}")
    # Now viewer solves puzzle1's secret answer
    guess_submit(puzzle=puzzle1, user=viewer, guess_text=puzzle1.secret_answer)
    response = client.get(reverse("team_detail", args=[team.pk]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    # Expects to see puzzle1's secret solve now but not puzzle3 or secret meta or supermeta secret
    assert soup.find(id=f"solve-secret-{puzzle1.natural_key_slug}")
    for puzzle in (puzzle3, supermeta):
        assert not soup.find(id=f"solve-secret-{puzzle.natural_key_slug}")
    assert not soup.find(id=f"solve-{secret_meta.natural_key_slug}")
    # Now viewer solves secret meta
    guess_submit(puzzle=secret_meta, user=viewer, guess_text=secret_meta.answer)
    response = client.get(reverse("team_detail", args=[team.pk]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    # Expects to see secret meta now
    assert soup.find(id=f"solve-{secret_meta.natural_key_slug}")
    # Still does not see puzzle3 or supermeta secret
    for puzzle in (puzzle3, supermeta):
        assert not soup.find(id=f"solve-secret-{puzzle.natural_key_slug}")

    # Now solves supermeta secret
    guess_submit(puzzle=supermeta, user=viewer, guess_text=supermeta.secret_answer)
    response = client.get(reverse("team_detail", args=[team.pk]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    # Expects to see supermeta secret now
    assert soup.find(id=f"solve-secret-{supermeta.natural_key_slug}")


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
    """Test that the secret leaderboard shows columns that should be visible to a user."""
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
