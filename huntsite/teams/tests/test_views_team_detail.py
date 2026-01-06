from bs4 import BeautifulSoup
from django.test import Client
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


def test_team_detail_achievements(client):
    team = UserFactory(team_name="Team Achiever")

    # No achievements yet
    response = client.get(reverse("team_detail", args=[team.pk]))
    assert response.status_code == 200
    content = response.content.decode()
    assert "Achievements:" not in content

    # Solves supermeta
    puzzle_state = team.puzzle_state
    puzzle_state.has_supermeta_solved = True
    puzzle_state.save()
    response = client.get(reverse("team_detail", args=[team.pk]))
    assert response.status_code == 200
    content = response.content.decode()
    assert "Achievements:" in content
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find("span", class_="achievement", attrs={"data-achievement": "confetti"})
    assert not soup.find("span", class_="achievement", attrs={"data-achievement": "star"})
    assert not soup.find("span", class_="achievement", attrs={"data-achievement": "cheese"})

    # Solves supermeta secret
    puzzle_state.has_supermeta_secret_solved = True
    puzzle_state.save()
    response = client.get(reverse("team_detail", args=[team.pk]))
    assert response.status_code == 200
    content = response.content.decode()
    assert "Achievements:" in content
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find("span", class_="achievement", attrs={"data-achievement": "confetti"})
    assert soup.find("span", class_="achievement", attrs={"data-achievement": "star"})
    assert not soup.find("span", class_="achievement", attrs={"data-achievement": "cheese"})


def test_team_detail_achievement_tested_supermeta(settings):
    """Achievements for past testers who solved supermeta should be hidden until hunt is ended."""
    supermeta = SuperMetaPuzzleFactory()

    anon_client = Client()
    past_tester = UserFactory(team_name="Past Tester", was_tester=True)
    past_tester_client = Client()
    past_tester_client.force_login(past_tester)
    viewer = UserFactory(team_name="Regular Team")
    viewer_client = Client()
    viewer_client.force_login(viewer)

    puzzle_state = past_tester.puzzle_state
    puzzle_state.has_supermeta_solved = True
    puzzle_state.has_supermeta_secret_solved = True
    puzzle_state.save()
    TestsolveFactory(user=past_tester, puzzle=supermeta)

    # Hunt is live
    for client in (anon_client, viewer_client, past_tester_client):
        settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
        settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=1)
        response = client.get(reverse("team_detail", args=[past_tester.pk]))
        assert response.status_code == 200
        content = response.content.decode()
        assert "Achievements:" not in content
        soup = BeautifulSoup(response.content, "html.parser")
        assert not soup.find("span", class_="achievement", attrs={"data-achievement": "confetti"})
        assert not soup.find("span", class_="achievement", attrs={"data-achievement": "star"})

    # Hunt is ended
    for client in (anon_client, viewer_client, past_tester_client):
        settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=3)
        settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)
        response = client.get(reverse("team_detail", args=[past_tester.pk]))
        assert response.status_code == 200
        content = response.content.decode()
        assert "Achievements:" in content
        soup = BeautifulSoup(response.content, "html.parser")
        assert soup.find("span", class_="achievement", attrs={"data-achievement": "confetti"})
        assert soup.find("span", class_="achievement", attrs={"data-achievement": "star"})


def test_team_detail_view_nonexistent(client):
    """Test that a nonexistent team returns a 404 (and not a server error)."""
    response = client.get(reverse("team_detail", args=[999]))
    assert response.status_code == 404
    assert "Not Found" in response.content.decode()


def test_team_detail_view_privileged(client):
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


def test_team_detail_past_tester(settings):
    """Test that past tester profiles are hidden until hunt is live."""
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    anon_client = Client()
    past_tester = UserFactory(team_name="Past Tester", was_tester=True)
    past_tester_client = Client()
    past_tester_client.force_login(past_tester)
    viewer = UserFactory(team_name="Regular Team")
    viewer_client = Client()
    viewer_client.force_login(viewer)

    # Before hunt is live, cannot view past tester profile
    for client in (anon_client, viewer_client):
        response = client.get(reverse("team_detail", args=[past_tester.pk]))
        assert response.status_code == 404

    # Past tester can view self profile
    response = past_tester_client.get(reverse("team_detail", args=[past_tester.pk]))
    assert response.status_code == 200
    assert past_tester.team_name in response.content.decode()

    # After hunt is live, can view past tester profile
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    for client in (anon_client, viewer_client):
        response = client.get(reverse("team_detail", args=[past_tester.pk]))
        assert response.status_code == 200
        assert past_tester.team_name in response.content.decode()


def test_team_detail_past_tester_full_hunt(client, settings):
    """Test that past tester profile has appropriate message if testsolved all puzzles."""
    past_tester = UserFactory(team_name="Past Tester", was_tester=True)
    full_past_tester = UserFactory(team_name="Past Full Tester", was_tester=True)

    feeders = [FeederPuzzleFactory() for _ in range(3)]
    metas = [MetaPuzzleFactory() for _ in range(2)]
    secret_meta = SecretMetaPuzzleFactory()
    supermeta = SuperMetaPuzzleFactory()
    all_puzzles = feeders + metas + [secret_meta, supermeta]

    # Past tester solved one feeder
    TestsolveFactory(puzzle=feeders[0], user=past_tester)

    # Full past tester testsolved all puzzles
    for puzzle in all_puzzles:
        TestsolveFactory(puzzle=puzzle, user=full_past_tester, hide_solve=True)

    # Hunt is live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)

    # Regular past tester
    response = client.get(reverse("team_detail", args=[past_tester.pk]))
    assert response.status_code == 200
    assert "helped testsolve part of the hunt" in response.content.decode()
    assert "helped testsolve the entire hunt" not in response.content.decode()

    # Full past tester
    response = client.get(reverse("team_detail", args=[full_past_tester.pk]))
    assert response.status_code == 200
    assert "helped testsolve part of the hunt" not in response.content.decode()
    assert "helped testsolve the entire hunt" in response.content.decode()


def test_team_detail_view_no_solves(client):
    """Viewing a team profile with no solves should show appropriate message."""
    team = UserFactory(team_name="Team Empty")

    response = client.get(reverse("team_detail", args=[team.pk]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(class_="solves-section")


def test_team_detail_view_secret_solves(client):
    """Viewing a team profile should only show secret solves if viewer is allowed to see them."""
    puzzle1 = FeederPuzzleFactory(answer="ANSWER A", secret_answer="SECRET ANSWER")
    puzzle2 = FeederPuzzleFactory(answer="ANSWER B")
    puzzle3 = FeederPuzzleFactory(answer="ANSWER C", secret_answer="ANOTHER SECRET ANSWER")
    meta = MetaPuzzleFactory(answer="META ANSWER")
    secret_meta = SecretMetaPuzzleFactory(answer="SECRET META ANSWER")
    supermeta = SuperMetaPuzzleFactory(answer="SUPER ANSWER", secret_answer="SUPER SECRET ANSWER")

    team = UserFactory(team_name="Team Inspected")
    viewer = UserFactory(team_name="Team Viewer")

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


def test_team_detail_view_secret_solves_post_hunt(client, settings):
    """Post-hunt, all secret solves should be visible and spoiler-tagged."""
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    puzzle1 = FeederPuzzleFactory(answer="ANSWER A", secret_answer="SECRET ANSWER")
    puzzle2 = FeederPuzzleFactory(answer="ANSWER B")
    puzzle3 = FeederPuzzleFactory(answer="ANSWER C", secret_answer="ANOTHER SECRET ANSWER")
    meta = MetaPuzzleFactory(answer="META ANSWER")
    secret_meta = SecretMetaPuzzleFactory(answer="SECRET META ANSWER")
    supermeta = SuperMetaPuzzleFactory(answer="SUPER ANSWER", secret_answer="SUPER SECRET ANSWER")

    team = UserFactory(team_name="Team Inspected")

    # Team Inspected has solved everything
    for puzzle in (puzzle1, puzzle2, puzzle3, meta, secret_meta, supermeta):
        guess_submit(puzzle=puzzle, user=team, guess_text=puzzle.answer)
        if puzzle.secret_answer:
            guess_submit(puzzle=puzzle, user=team, guess_text=puzzle.secret_answer)

    # Anonymous inspects Team Inspected
    response = client.get(reverse("team_detail", args=[team.pk]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    # Normal solves show up
    for puzzle in (puzzle1, puzzle2, puzzle3, meta, supermeta):
        assert soup.find(id=f"solve-{puzzle.natural_key_slug}")
    # Secret solves show up with spoiler tag
    for puzzle in (puzzle1, puzzle3, supermeta):
        secret_row = soup.find(id=f"solve-secret-{puzzle.natural_key_slug}")
        assert secret_row
        assert "spoiler-cell" in secret_row.decode_contents()
    # Secret meta shows up with spoiler tag
    secret_meta_row = soup.find(id=f"solve-{secret_meta.natural_key_slug}")
    assert secret_meta_row
    assert "spoiler-cell" in secret_meta_row.decode_contents()


def test_team_detail_view_feeder_solves(settings):
    """Test that feeder solves are shown spoiler-free appropriately based on available date for
    viewer."""
    available_feeders = [
        FeederPuzzleFactory(
            available_at=timezone.now() - timezone.timedelta(days=i + 1), calendar_day=10 - (i + 1)
        )
        for i in range(3)
    ]
    unavailable_feeders = [
        FeederPuzzleFactory(
            available_at=timezone.now() + timezone.timedelta(days=i + 1), calendar_day=10 + (i + 1)
        )
        for i in range(2)
    ]

    anon_client = Client()
    team = UserFactory(team_name="Team")
    team_client = Client()
    team_client.force_login(team)
    viewer = UserFactory(team_name="Team Viewer")
    viewer_client = Client()
    viewer_client.force_login(viewer)

    for puzzle in available_feeders + unavailable_feeders:
        guess_submit(puzzle=puzzle, user=team, guess_text=puzzle.answer)

    # LIVE HUNT
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)

    # Anonymous and Viewer should only see available puzzles
    for client in (anon_client, viewer_client):
        response = client.get(reverse("team_detail", args=[team.pk]))
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        solve_table_body = soup.find("table", class_="solves").find("tbody")
        # Expect three available feeder entries that title links shown
        rows = solve_table_body.find_all("tr")
        assert len(rows) == 5
        for puzzle in available_feeders:
            assert puzzle.title in solve_table_body.text
            assert puzzle.symbol in solve_table_body.text
        for puzzle in unavailable_feeders:
            assert puzzle.title not in solve_table_body.text
            assert puzzle.symbol not in solve_table_body.text
        # The title "Puzzle" should appear 2 times for the unavailable feeders
        assert solve_table_body.text.count("Puzzle") == 2
        assert len(solve_table_body.find_all("i", class_="bi bi-calendar")) == 2

    # Team views as self, can see all puzzles
    response = team_client.get(reverse("team_detail", args=[team.pk]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    solve_table_body = soup.find("table", class_="solves").find("tbody")
    # Expect five feeder entries that have title links shown
    rows = solve_table_body.find_all("tr")
    assert len(rows) == 5
    for puzzle in available_feeders + unavailable_feeders:
        assert puzzle.title in solve_table_body.text


def test_team_detail_view_meta_solves(settings):
    """Test that meta solves are shown or spoiler-free appropriately based on hunt state and
    viewer."""
    metas = [MetaPuzzleFactory() for _ in range(2)]

    anon_client = Client()
    team = UserFactory(team_name="Team")
    team_client = Client()
    team_client.force_login(team)
    viewer = UserFactory(team_name="Team Viewer")
    viewer_client = Client()
    viewer_client.force_login(viewer)

    guess_submit(puzzle=metas[0], user=team, guess_text=metas[0].answer)
    guess_submit(puzzle=metas[1], user=team, guess_text=metas[1].answer)

    # LIVE HUNT
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)

    # Anonymous and Viewer should not see symbols or titles
    for client in (anon_client, viewer_client):
        response = client.get(reverse("team_detail", args=[team.pk]))
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        solve_table_body = soup.find("table", class_="solves").find("tbody")
        # Expect two meta entries that don't have symbols or title links shown
        rows = solve_table_body.find_all("tr")
        assert len(rows) == 2
        for meta in metas:
            assert meta.symbol not in solve_table_body.text
            assert meta.title not in solve_table_body.text
        for row in rows:
            puzzle_symbol_cell = row.find("td", class_="puzzle-symbol")
            assert puzzle_symbol_cell.text.strip() == "M"
            puzzle_title_cell = row.find("td", class_="puzzle-title")
            assert puzzle_title_cell.text.strip() == "Metapuzzle"
            assert not puzzle_title_cell.find("a")

    # Team views as self, can see symbols and titles
    response = team_client.get(reverse("team_detail", args=[team.pk]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    solve_table_body = soup.find("table", class_="solves").find("tbody")
    # Expect two meta entries that have symbols and title links shown
    rows = solve_table_body.find_all("tr")
    assert len(rows) == 2
    for meta in metas:
        assert meta.symbol in solve_table_body.text
        assert meta.title in solve_table_body.text

    # Now hunt is ended
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=4)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=2)

    # Anonymous and Viewer can now see symbol and title
    client.logout()
    for client in (anon_client, viewer_client):
        response = client.get(reverse("team_detail", args=[team.pk]))
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        solve_table_body = soup.find("table", class_="solves").find("tbody")
        # Expect two meta entries that have symbols and title links shown
        rows = solve_table_body.find_all("tr")
        assert len(rows) == 2
        for meta in metas:
            assert meta.symbol in solve_table_body.text
            assert meta.title in solve_table_body.text


def test_team_detail_view_supermeta_solves(settings):
    """Test that supermeta solves are shown or spoiler-free appropriately based on hunt state and
    viewer."""
    supermeta = SuperMetaPuzzleFactory()

    anon_client = Client()
    team = UserFactory(team_name="Team")
    team_client = Client()
    team_client.force_login(team)
    viewer = UserFactory(team_name="Team Viewer")
    viewer_client = Client()
    viewer_client.force_login(viewer)
    viewer_unlocked_supermeta = UserFactory(team_name="Team Viewer Unlocked")
    unlocked_viewer_client = Client()
    unlocked_viewer_client.force_login(viewer_unlocked_supermeta)

    guess_submit(puzzle=supermeta, user=team, guess_text=supermeta.answer)
    supermeta_unlock(viewer_unlocked_supermeta)

    # LIVE HUNT
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)

    # Anonymous and Viewer should not see symbol or title
    for client in (anon_client, viewer_client):
        response = client.get(reverse("team_detail", args=[team.pk]))
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        solve_table_body = soup.find("table", class_="solves").find("tbody")
        # Expect one supermeta entry that doesn't have symbol or title link shown
        rows = solve_table_body.find_all("tr")
        assert len(rows) == 1
        assert supermeta.symbol not in solve_table_body.text
        assert supermeta.title not in solve_table_body.text
        puzzle_symbol_cell = rows[0].find("td", class_="puzzle-symbol")
        assert puzzle_symbol_cell.text.strip() == supermeta.symbol_spoilerfree
        puzzle_title_cell = rows[0].find("td", class_="puzzle-title")
        assert puzzle_title_cell.text.strip() == "Finale"
        assert not puzzle_title_cell.find("a")

    # Viewer who unlocked supermeta and Team can see symbol and title
    for client in (unlocked_viewer_client, team_client):
        response = client.get(reverse("team_detail", args=[team.pk]))
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        solve_table_body = soup.find("table", class_="solves").find("tbody")
        # Expect one supermeta entry that has symbol and title link shown
        rows = solve_table_body.find_all("tr")
        assert len(rows) == 1
        assert supermeta.symbol in solve_table_body.text
        assert supermeta.title in solve_table_body.text

    # Supermeta is auto-unlocked, now everyone can see it
    supermeta.auto_unlock_at = timezone.now() - timezone.timedelta(days=1)
    supermeta.save()
    for client in (anon_client, viewer_client, team_client, unlocked_viewer_client):
        response = client.get(reverse("team_detail", args=[team.pk]))
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        solve_table_body = soup.find("table", class_="solves").find("tbody")
        # Expect one supermeta entry that has symbol and title link shown
        rows = solve_table_body.find_all("tr")
        assert len(rows) == 1
        assert supermeta.symbol in solve_table_body.text
        assert supermeta.title in solve_table_body.text

    # Now hunt is ended, everyone can see symbol and title
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=4)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=2)

    viewer_client.logout()
    viewer_client.force_login(viewer)
    for client in (anon_client, viewer_client, team_client, unlocked_viewer_client):
        response = client.get(reverse("team_detail", args=[team.pk]))
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        solve_table_body = soup.find("table", class_="solves").find("tbody")
        # Expect one supermeta entry that has symbol and title link shown
        rows = solve_table_body.find_all("tr")
        assert len(rows) == 1
        assert supermeta.symbol in solve_table_body.text
        assert supermeta.title in solve_table_body.text


def test_team_detail_view_solve_time(settings):
    """Only self or organizer should see solve times while hunt is live."""

    anon_client = Client()
    team = UserFactory(team_name="Team")
    team_client = Client()
    team_client.force_login(team)
    viewer = UserFactory(team_name="Viewer")
    viewer_client = Client()
    viewer_client.force_login(viewer)
    organizer = UserFactory(team_name="Organizer", is_organizer=True)
    organizer_client = Client()
    organizer_client.force_login(organizer)

    puzzle = FeederPuzzleFactory()
    guess_submit(puzzle=puzzle, user=team, guess_text=puzzle.answer)

    # LIVE HUNT
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)

    # Anonymous and Viewer should not see solve times
    for client in (anon_client, viewer_client):
        response = client.get(reverse("team_detail", args=[team.pk]))
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        solve_table = soup.find("table", class_="solves")
        assert "Solve Time" not in solve_table.find("thead").text
        assert not solve_table.find("td", class_="solve-time")

    # Team and Organizer can see solve time
    for client in (team_client, organizer_client):
        response = client.get(reverse("team_detail", args=[team.pk]))
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        solve_table = soup.find("table", class_="solves")
        assert "Solve Time" in solve_table.find("thead").text
        assert solve_table.find("td", class_="solve-time")

    # Now hunt is ended
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=4)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=2)

    viewer_client.logout()
    viewer_client.force_login(viewer)

    for client in (anon_client, viewer_client):
        response = client.get(reverse("team_detail", args=[team.pk]))
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        solve_table = soup.find("table", class_="solves")
        assert "Solve Time" in solve_table.find("thead").text
        assert solve_table.find("td", class_="solve-time")


def test_team_detail_past_tester_hide_solves(settings):
    """Testsolves marked with hide_solve should not be shown on team detail views."""
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=1)

    anon_client = Client()
    past_tester = UserFactory(team_name="Past Tester", was_tester=True)
    tester_client = Client()
    tester_client.force_login(past_tester)

    puzzle1 = FeederPuzzleFactory(available_at=timezone.now() - timezone.timedelta(days=2))
    puzzle2 = FeederPuzzleFactory(available_at=timezone.now() - timezone.timedelta(days=1))

    for puzzle in (puzzle1, puzzle2):
        guess_submit(puzzle=puzzle, user=past_tester, guess_text=puzzle.answer)

    # Create testsolves, one with hide_solve=True
    TestsolveFactory(puzzle=puzzle1, user=past_tester, hide_solve=True)
    testsolve2 = TestsolveFactory(puzzle=puzzle2, user=past_tester, hide_solve=True)

    # Anonymous user should not see any solves
    response = anon_client.get(reverse("team_detail", args=[past_tester.pk]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find("table", class_="solves")

    # Now set testsolve2 to not hide
    testsolve2.hide_solve = False
    testsolve2.save()

    # Anonymous should see puzzle 2 but not puzzle 1
    response = anon_client.get(reverse("team_detail", args=[past_tester.pk]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    solve_table_body = soup.find("table", class_="solves").find("tbody")
    rows = solve_table_body.find_all("tr")
    assert len(rows) == 1
    assert puzzle2.title in solve_table_body.text
    assert puzzle1.title not in solve_table_body.text

    # Past tester viewing self should see both puzzles
    response = tester_client.get(reverse("team_detail", args=[past_tester.pk]))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    solve_table_body = soup.find("table", class_="solves").find("tbody")
    rows = solve_table_body.find_all("tr")
    assert len(rows) == 2
    assert puzzle1.title in solve_table_body.text
    assert puzzle2.title in solve_table_body.text

    # Now hunt is ended, anonymous should see both puzzles
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=3)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    for client in (anon_client, tester_client):
        response = client.get(reverse("team_detail", args=[past_tester.pk]))
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        solve_table_body = soup.find("table", class_="solves").find("tbody")
        rows = solve_table_body.find_all("tr")
        assert len(rows) == 2
        assert puzzle1.title in solve_table_body.text
        assert puzzle2.title in solve_table_body.text
