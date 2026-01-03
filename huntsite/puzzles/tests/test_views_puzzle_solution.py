from string import ascii_uppercase

from bs4 import BeautifulSoup
from django.test import Client
from django.urls import reverse
from django.utils import dateformat, timezone
import pytest
from pytest_django.asserts import assertRedirects, assertTemplateNotUsed

from huntsite.core.sessions import set_time_travel_at
from huntsite.puzzles.factories import (
    CannedHintFactory,
    ErratumFactory,
    FeederPuzzleFactory,
    MetaPuzzleFactory,
    SecretMetaPuzzleFactory,
    SuperMetaPuzzleFactory,
)
from huntsite.puzzles.models import Guess
from huntsite.puzzles.services import (
    SECRET_META_UNLOCK_SOLVE_COUNT,
    SUPERMETA_UNLOCK_META_SOLVE_COUNT,
    guess_list_for_puzzle_and_user,
    guess_submit,
    secret_meta_mark_solved,
    secret_meta_unlock,
    supermeta_unlock,
)
from huntsite.users.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_puzzle_solution_view_hunt_state(settings):
    anon_client = Client()
    team_client = Client()
    team = UserFactory()
    team_client.force_login(team)
    supertester_client = Client()
    supertester = UserFactory(is_supertester=True)
    supertester_client.force_login(supertester)

    feeder = FeederPuzzleFactory()
    meta = MetaPuzzleFactory()
    secret_meta = SecretMetaPuzzleFactory()
    supermeta = SuperMetaPuzzleFactory()

    # Prehunt
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)
    # Should not be able to view solutions
    for client in (anon_client, team_client):
        for puzzle in (feeder, meta, secret_meta, supermeta):
            response = client.get(puzzle.get_solution_absolute_url())
            assert response.status_code == 404
    # Supertesters can view solutions
    for puzzle in (feeder, meta, secret_meta, supermeta):
        response = supertester_client.get(puzzle.get_solution_absolute_url())
        assert response.status_code == 200
        assert f"Solution: {puzzle.title}" in response.content.decode()

    # Hunt live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=1)
    # Still should not be able to view solutions
    for client in (anon_client, team_client):
        for puzzle in (feeder, meta, secret_meta, supermeta):
            response = client.get(puzzle.get_solution_absolute_url())
            assert response.status_code == 404
    # Team unlocks secret meta and supermeta but still can't view solutions
    secret_meta_unlock(team)
    supermeta_unlock(team)
    for puzzle in (secret_meta, supermeta):
        response = team_client.get(puzzle.get_solution_absolute_url())
        assert response.status_code == 404
    # Supertesters can view solutions
    for puzzle in (feeder, meta, secret_meta, supermeta):
        response = supertester_client.get(puzzle.get_solution_absolute_url())
        assert response.status_code == 200
        assert f"Solution: {puzzle.title}" in response.content.decode()

    # Hunt ended
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)
    # Now everyone can view solutions
    for client in (anon_client, team_client, supertester_client):
        for puzzle in (feeder, meta, secret_meta, supermeta):
            response = client.get(puzzle.get_solution_absolute_url())
            assert response.status_code == 200
            assert f"Solution: {puzzle.title}" in response.content.decode()


def test_puzzle_solution_answer_and_pdf(client, settings):
    puzzle = FeederPuzzleFactory(solution_pdf_url="https://example.com/solution.pdf")
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    # Make some users that have some solves
    teams = [UserFactory() for _ in range(10)]
    for team in teams[:7]:
        guess_submit(puzzle, team, puzzle.answer)

    response = client.get(puzzle.get_solution_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    answer_key = soup.find(id="answer-key")
    assert answer_key is not None
    assert f"Answer: {puzzle.answer}" in answer_key.get_text(strip=True, separator=" ")
    solve_stats = soup.find(id="solve-stats")
    assert solve_stats is not None
    assert "Solves: 7" in solve_stats.text
    assert "Solution PDF Viewer" in response.content.decode()
    assert "https://example.com/solution.pdf" in response.content.decode()


def test_puzzle_solution_secret_answer_and_pdf(client, settings):
    puzzle = FeederPuzzleFactory(solution_pdf_url="https://example.com/solution1.pdf")
    puzzle_with_secret = FeederPuzzleFactory(
        secret_answer="SECRET",
        solution_pdf_url="https://example.com/solution2.pdf",
        secret_solution_pdf_url="https://example.com/secret_solution2.pdf",
    )
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    # Make some users that have some solves
    teams = [UserFactory() for _ in range(10)]
    for team in teams[:7]:
        guess_submit(puzzle, team, puzzle.answer)
    for team in teams[:5]:
        guess_submit(puzzle_with_secret, team, puzzle_with_secret.answer)
    for team in teams[:3]:
        guess_submit(puzzle_with_secret, team, puzzle_with_secret.secret_answer)

    # Puzzle without secret answer
    response = client.get(puzzle.get_solution_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    answer_key = soup.find(id="answer-key")
    assert answer_key is not None
    assert f"Answer: {puzzle.answer}" in answer_key.get_text(strip=True, separator=" ")
    solve_stats = soup.find(id="solve-stats")
    assert solve_stats is not None
    assert "Solves: 7" in solve_stats.text
    assert "Solution PDF Viewer" in response.content.decode()
    assert "https://example.com/solution1.pdf" in response.content.decode()
    # Should not have secret answer key or PDF
    assert "This puzzle does not have a secret answer." in response.content.decode()
    secret_answer_key = soup.find(id="secret-answer-key")
    assert secret_answer_key is None
    assert "Secret Solution PDF Viewer" not in response.content.decode()

    # Puzzle with secret answer
    response = client.get(puzzle_with_secret.get_solution_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    # Main tab
    answer_key = soup.find(id="answer-key")
    assert answer_key is not None
    assert f"Answer: {puzzle_with_secret.answer}" in answer_key.get_text(strip=True, separator=" ")
    solve_stats = soup.find(id="solve-stats")
    assert solve_stats is not None
    assert "Solves: 5" in solve_stats.text
    assert "Solution PDF Viewer" in response.content.decode()
    assert "https://example.com/solution2.pdf" in response.content.decode()
    # Secret answer tab
    secret_answer_key = soup.find(id="secret-answer-key")
    assert secret_answer_key is not None
    assert f"Secret Answer: {puzzle_with_secret.secret_answer}" in secret_answer_key.get_text(
        strip=True, separator=" "
    )
    secret_solve_stats = soup.find(id="secret-solve-stats")
    assert secret_solve_stats is not None
    assert "Secret Solves: 3" in secret_solve_stats.text
    assert "Secret Solution PDF Viewer" in response.content.decode()
    assert "https://example.com/secret_solution2.pdf" in response.content.decode()
