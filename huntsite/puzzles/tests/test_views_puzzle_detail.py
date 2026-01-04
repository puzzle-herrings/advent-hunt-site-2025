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


def test_puzzle_detail_requires_login(client):
    """Puzzle detail page requires logged in user."""
    puzzle = FeederPuzzleFactory()

    response = client.get(puzzle.get_absolute_url())
    assertRedirects(response, f"/accounts/login/?next={puzzle.get_absolute_url()}")

    user = UserFactory()
    client.force_login(user)
    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    assert puzzle.title in response.content.decode()


def test_puzzle_detail_feeder_visibility(client):
    """Puzzle detail page for feeder should only be visible if after available_at."""
    puzzle = FeederPuzzleFactory(available_at=timezone.now() + timezone.timedelta(days=1))

    # Regular user cannot see unavailable puzzle
    user = UserFactory()
    client.force_login(user)

    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 404

    # Make puzzle available, regular user can see
    puzzle.available_at = timezone.now() - timezone.timedelta(days=1)
    puzzle.save()
    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    assert puzzle.title in response.content.decode()


def test_puzzle_detail_feeder_visibility_tester(client):
    """Puzzle detail page for feeder should only be visible to tester if time traveling to after
    available_at."""

    puzzle = FeederPuzzleFactory(available_at=timezone.now() + timezone.timedelta(days=1))

    # Tester cannot see unavailable puzzle without time travel
    tester = UserFactory(is_tester=True)
    client.force_login(tester)

    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 404

    # Tester can see unavailable puzzle with time travel
    session = client.session
    set_time_travel_at(session, puzzle.available_at + timezone.timedelta(minutes=1))
    session.save()

    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    assert puzzle.title in response.content.decode()


def test_puzzle_detail_feeder_visibility_supertester(client):
    """Puzzle detail page for feeder should always be visible to supertester, regardless of
    available_at."""

    puzzle = FeederPuzzleFactory(available_at=timezone.now() + timezone.timedelta(days=1))

    # Supertester can see unavailable puzzle
    supertester = UserFactory(is_supertester=True)
    client.force_login(supertester)

    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    assert puzzle.title in response.content.decode()


def test_puzzle_detail_feeder_visibility_hunt_ended(client, settings):
    """Puzzle detail page for feeder should be visible to everyone after hunt ended."""
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=5)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    puzzle = FeederPuzzleFactory(available_at=timezone.now() - timezone.timedelta(days=5))

    # Anonymous user can see puzzle after hunt ended
    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    assert puzzle.title in response.content.decode()


def test_puzzle_detail_meta_visibility(client, settings):
    """Puzzle detail page for meta should only be visible if hunt state is LIVE."""
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)

    meta = MetaPuzzleFactory()

    # Regular user cannot see meta puzzle before hunt is live
    user = UserFactory()
    client.force_login(user)

    response = client.get(meta.get_absolute_url())
    assert response.status_code == 404

    # Make hunt live, regular user can see meta puzzle
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)

    response = client.get(meta.get_absolute_url())
    assert response.status_code == 200
    assert meta.title in response.content.decode()


def test_puzzle_detail_meta_visibility_tester(client, settings):
    """Puzzle detail page for meta should only be visible to tester if time traveling to after
    hunt is live."""

    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)

    meta = MetaPuzzleFactory()

    # Tester cannot see meta puzzle before hunt is live without time travel
    tester = UserFactory(is_tester=True)
    client.force_login(tester)

    response = client.get(meta.get_absolute_url())
    assert response.status_code == 404

    # Tester can see meta puzzle with time travel
    session = client.session
    set_time_travel_at(session, settings.HUNT_IS_LIVE_DATETIME + timezone.timedelta(minutes=1))
    session.save()

    response = client.get(meta.get_absolute_url())
    assert response.status_code == 200
    assert meta.title in response.content.decode()


def test_puzzle_detail_meta_visibility_supertester(client, settings):
    """Puzzle detail page for meta should always be visible to supertester, regardless of hunt
    state."""

    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)

    meta = MetaPuzzleFactory()

    # Supertester can see meta puzzle before hunt is live
    supertester = UserFactory(is_supertester=True)
    client.force_login(supertester)

    response = client.get(meta.get_absolute_url())
    assert response.status_code == 200
    assert meta.title in response.content.decode()


def test_puzzle_detail_meta_visibility_hunt_ended(client, settings):
    """Puzzle detail page for meta should be visible to everyone after hunt ended."""
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=5)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    meta = MetaPuzzleFactory()

    # Anonymous user can see meta puzzle after hunt ended
    response = client.get(meta.get_absolute_url())
    assert response.status_code == 200
    assert meta.title in response.content.decode()


def test_puzzle_detail_secret_meta_visibility(client):
    """Puzzle detail page for secret meta should only be visible if user has unlocked it."""
    secret_meta = SecretMetaPuzzleFactory()

    # Regular user cannot see secret meta puzzle before unlocking
    user = UserFactory()
    client.force_login(user)

    response = client.get(secret_meta.get_absolute_url())
    assert response.status_code == 404

    # Unlock secret meta, regular user can see
    secret_meta_unlock(user)

    response = client.get(secret_meta.get_absolute_url())
    assert response.status_code == 200
    assert secret_meta.title in response.content.decode()


def test_puzzle_detail_secret_meta_visibility_tester(client):
    """Puzzle detail page for secret meta should only be visible to tester if unlocked."""
    secret_meta = SecretMetaPuzzleFactory()

    # Tester cannot see secret meta puzzle before unlocking
    tester = UserFactory(is_tester=True)
    client.force_login(tester)

    response = client.get(secret_meta.get_absolute_url())
    assert response.status_code == 404

    # Unlock secret meta, tester can see
    secret_meta_unlock(tester)

    response = client.get(secret_meta.get_absolute_url())
    assert response.status_code == 200
    assert secret_meta.title in response.content.decode()


def test_puzzle_detail_secret_meta_visibility_supertester(client):
    """Puzzle detail page for secret meta should always be visible to supertester."""
    secret_meta = SecretMetaPuzzleFactory()

    # Supertester can see secret meta puzzle before unlocking
    supertester = UserFactory(is_supertester=True)
    client.force_login(supertester)

    response = client.get(secret_meta.get_absolute_url())
    assert response.status_code == 200
    assert secret_meta.title in response.content.decode()


def test_puzzle_detail_secret_meta_visibility_hunt_ended(client, settings):
    """Puzzle detail page for secret meta should be visible to everyone after hunt ended."""
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=5)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    secret_meta = SecretMetaPuzzleFactory()

    # Anonymous user can see secret meta puzzle after hunt ended
    response = client.get(secret_meta.get_absolute_url())
    assert response.status_code == 200
    assert secret_meta.title in response.content.decode()


def test_puzzle_detail_supermeta_visibility(client):
    """Puzzle detail page for supermeta should only be visible if user has unlocked it."""
    supermeta = SuperMetaPuzzleFactory()

    # Regular user cannot see supermeta puzzle before unlocking
    user = UserFactory()
    client.force_login(user)

    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 404

    # Unlock supermeta, regular user can see
    supermeta_unlock(user)

    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 200
    assert supermeta.title in response.content.decode()


def test_puzzle_detail_supermeta_visibility_auto_unlocked(client):
    """Puzzle detail page for supermeta should be visible if auto-unlocked."""
    supermeta = SuperMetaPuzzleFactory(auto_unlock_at=timezone.now() + timezone.timedelta(days=1))

    user = UserFactory()
    client.force_login(user)

    # Regular user cannot see supermeta puzzle before unlocking and before auto-unlock time
    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 404

    supermeta.auto_unlock_at = timezone.now() - timezone.timedelta(minutes=1)
    supermeta.save()

    # Can see supermeta puzzle after auto-unlock time
    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 200
    assert supermeta.title in response.content.decode()

    # Unlocking via normal way shouldn't break anything
    supermeta_unlock(user)

    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 200
    assert supermeta.title in response.content.decode()


def test_puzzle_detail_supermeta_visibility_tester(client):
    """Puzzle detail page for supermeta should only be visible to tester if unlocked."""
    supermeta = SuperMetaPuzzleFactory()

    # Tester cannot see supermeta puzzle before unlocking
    tester = UserFactory(is_tester=True)
    client.force_login(tester)

    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 404

    # Unlock supermeta, tester can see
    supermeta_unlock(tester)

    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 200
    assert supermeta.title in response.content.decode()


def test_puzzle_detail_supermeta_visibility_supertester(client):
    """Puzzle detail page for supermeta should always be visible to supertester."""
    supermeta = SuperMetaPuzzleFactory()

    # Supertester can see supermeta puzzle before unlocking
    supertester = UserFactory(is_supertester=True)
    client.force_login(supertester)

    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 200
    assert supermeta.title in response.content.decode()


def test_puzzle_detail_supermeta_visibility_hunt_ended(client, settings):
    """Puzzle detail page for supermeta should be visible to everyone after hunt ended."""
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=5)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    supermeta = SuperMetaPuzzleFactory()

    # Anonymous user can see supermeta puzzle after hunt ended
    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 200
    assert supermeta.title in response.content.decode()


def test_puzzle_detail_no_answer_in_source(client):
    """Puzzle detail should not include answer in HTML source if not solved."""
    user = UserFactory()
    client.force_login(user)

    puzzle1 = FeederPuzzleFactory(
        answer="FIRST ANSWER", available_at=timezone.now() - timezone.timedelta(days=1)
    )
    response = client.get(puzzle1.get_absolute_url())
    assert response.status_code == 200
    assert "FIRST ANSWER" not in response.content.decode()
    assert "FIRSTANSWER" not in response.content.decode()
    assert "first answer" not in response.content.decode()
    assert "firstanswer" not in response.content.decode()

    # Second puzzle shouldn't affect this one
    puzzle2 = FeederPuzzleFactory(
        answer="SECOND ANSWER", available_at=timezone.now() - timezone.timedelta(days=1)
    )
    guess_submit(puzzle=puzzle2, user=user, guess_text="FIRST ANSWER")
    guess_submit(puzzle=puzzle2, user=user, guess_text="SECOND ANSWER")

    response = client.get(puzzle1.get_absolute_url())
    assert response.status_code == 200
    assert "FIRST ANSWER" not in response.content.decode()
    assert "FIRSTANSWER" not in response.content.decode()
    assert "first answer" not in response.content.decode()
    assert "firstanswer" not in response.content.decode()
    # Second puzzle's answer also should not appear
    assert "SECOND ANSWER" not in response.content.decode()
    assert "SECONDANSWER" not in response.content.decode()
    assert "second answer" not in response.content.decode()
    assert "secondanswer" not in response.content.decode()

    # Submit a wrong guess so that the guess table appears, still should not show answer
    guess_submit(puzzle=puzzle1, user=user, guess_text="WRONG GUESS")
    response = client.get(puzzle1.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(class_="guess-list-table")
    assert "FIRST ANSWER" not in response.content.decode()
    assert "FIRSTANSWER" not in response.content.decode()
    assert "first answer" not in response.content.decode()
    assert "firstanswer" not in response.content.decode()

    # Another user shouldn't affect this one
    other_user = UserFactory()
    guess_submit(puzzle=puzzle1, user=other_user, guess_text="FIRST ANSWER")
    response = client.get(puzzle1.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(class_="guess-list-table")
    assert "FIRST ANSWER" not in response.content.decode()
    assert "FIRSTANSWER" not in response.content.decode()
    assert "first answer" not in response.content.decode()
    assert "firstanswer" not in response.content.decode()


def test_puzzle_detail_no_intermediate_answer_in_source(client):
    """Puzzle detail should not include answer or intermediate answers in HTML source if not
    solved."""
    user = UserFactory()
    client.force_login(user)

    puzzle1 = FeederPuzzleFactory(
        answer="FIRST ANSWER",
        available_at=timezone.now() - timezone.timedelta(days=1),
        intermediate_answers=["INTERMEDIATE A", "INTERMEDIATE B"],
    )

    puzzle2 = FeederPuzzleFactory(
        answer="SECOND ANSWER",
        available_at=timezone.now() - timezone.timedelta(days=1),
        intermediate_answers=["INTERMEDIATE C", "INTERMEDIATE D"],
    )

    guess_submit(puzzle=puzzle2, user=user, guess_text="FIRST ANSWER")
    guess_submit(puzzle=puzzle2, user=user, guess_text="INTERMEDIATE C")
    guess_submit(puzzle=puzzle2, user=user, guess_text="INTERMEDIATE D")
    guess_submit(puzzle=puzzle2, user=user, guess_text="SECOND ANSWER")

    response = client.get(puzzle1.get_absolute_url())
    assert response.status_code == 200

    assert "FIRST ANSWER" not in response.content.decode()
    assert "FIRSTANSWER" not in response.content.decode()
    assert "first answer" not in response.content.decode()
    assert "firstanswer" not in response.content.decode()
    assert "INTERMEDIATE A" not in response.content.decode()
    assert "INTERMEDIATEA" not in response.content.decode()
    assert "intermediate a" not in response.content.decode()
    assert "intermediatea" not in response.content.decode()
    assert "INTERMEDIATE B" not in response.content.decode()
    assert "INTERMEDIATEB" not in response.content.decode()
    assert "intermediate b" not in response.content.decode()
    assert "intermediateb" not in response.content.decode()

    # Submit a wrong guess so that the guess table appears, still should not show answer
    guess_submit(puzzle=puzzle1, user=user, guess_text="WRONG GUESS")
    response = client.get(puzzle1.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(class_="guess-list-table")
    assert "FIRST ANSWER" not in response.content.decode()
    assert "FIRSTANSWER" not in response.content.decode()
    assert "first answer" not in response.content.decode()
    assert "firstanswer" not in response.content.decode()
    assert "INTERMEDIATE A" not in response.content.decode()
    assert "INTERMEDIATEA" not in response.content.decode()
    assert "intermediate a" not in response.content.decode()
    assert "intermediatea" not in response.content.decode()
    assert "INTERMEDIATE B" not in response.content.decode()
    assert "INTERMEDIATEB" not in response.content.decode()
    assert "intermediate b" not in response.content.decode()
    assert "intermediateb" not in response.content.decode()

    # Another user shouldn't affect this one
    other_user = UserFactory()
    guess_submit(puzzle=puzzle1, user=other_user, guess_text="INTERMEDIATE A")
    guess_submit(puzzle=puzzle1, user=other_user, guess_text="INTERMEDIATE B")
    guess_submit(puzzle=puzzle1, user=other_user, guess_text="FIRST ANSWER")
    response = client.get(puzzle1.get_absolute_url())
    assert response.status_code == 200
    assert "FIRST ANSWER" not in response.content.decode()
    assert "FIRSTANSWER" not in response.content.decode()
    assert "first answer" not in response.content.decode()
    assert "firstanswer" not in response.content.decode()
    assert "INTERMEDIATE A" not in response.content.decode()
    assert "INTERMEDIATEA" not in response.content.decode()
    assert "intermediate a" not in response.content.decode()
    assert "intermediatea" not in response.content.decode()
    assert "INTERMEDIATE B" not in response.content.decode()
    assert "INTERMEDIATEB" not in response.content.decode()
    assert "intermediate b" not in response.content.decode()
    assert "intermediateb" not in response.content.decode()


def test_puzzle_detail_no_secret_answer_in_source(client):
    """Puzzle detail should not include secret answer in HTML source if not solved."""
    user = UserFactory()
    client.force_login(user)

    puzzle1 = FeederPuzzleFactory(
        answer="FIRST ANSWER",
        secret_answer="FIRST SECRET ANSWER",
        available_at=timezone.now() - timezone.timedelta(days=1),
    )

    puzzle2 = FeederPuzzleFactory(
        answer="SECOND ANSWER",
        secret_answer="SECOND SECRET ANSWER",
        available_at=timezone.now() - timezone.timedelta(days=1),
    )

    guess_submit(puzzle=puzzle2, user=user, guess_text="FIRST ANSWER")
    guess_submit(puzzle=puzzle2, user=user, guess_text="SECOND ANSWER")
    guess_submit(puzzle=puzzle2, user=user, guess_text="FIRST SECRET ANSWER")
    guess_submit(puzzle=puzzle2, user=user, guess_text="SECOND SECRET ANSWER")

    response = client.get(puzzle1.get_absolute_url())
    assert response.status_code == 200
    assert "FIRST ANSWER" not in response.content.decode()
    assert "FIRSTANSWER" not in response.content.decode()
    assert "first answer" not in response.content.decode()
    assert "firstanswer" not in response.content.decode()
    assert "FIRST SECRET ANSWER" not in response.content.decode()
    assert "FIRSTSECRETANSWER" not in response.content.decode()
    assert "first secret answer" not in response.content.decode()
    assert "firstsecretanswer" not in response.content.decode()

    # Submit a wrong guess so that the guess table appears, still should not show secret answer
    guess_submit(puzzle=puzzle1, user=user, guess_text="WRONG GUESS")
    response = client.get(puzzle1.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(class_="guess-list-table")
    assert "FIRST ANSWER" not in response.content.decode()
    assert "FIRSTANSWER" not in response.content.decode()
    assert "first answer" not in response.content.decode()
    assert "firstanswer" not in response.content.decode()
    assert "FIRST SECRET ANSWER" not in response.content.decode()
    assert "FIRSTSECRETANSWER" not in response.content.decode()
    assert "first secret answer" not in response.content.decode()
    assert "firstsecretanswer" not in response.content.decode()

    # Another user shouldn't affect this one
    other_user = UserFactory()
    guess_submit(puzzle=puzzle1, user=other_user, guess_text="FIRST ANSWER")
    guess_submit(puzzle=puzzle1, user=other_user, guess_text="FIRST SECRET ANSWER")
    response = client.get(puzzle1.get_absolute_url())
    assert response.status_code == 200
    assert "FIRST ANSWER" not in response.content.decode()
    assert "FIRSTANSWER" not in response.content.decode()
    assert "first answer" not in response.content.decode()
    assert "firstanswer" not in response.content.decode()
    assert "FIRST SECRET ANSWER" not in response.content.decode()
    assert "FIRSTSECRETANSWER" not in response.content.decode()
    assert "first secret answer" not in response.content.decode()
    assert "firstsecretanswer" not in response.content.decode()


def test_puzzle_detail_no_secret_in_source(client):
    """Puzzle detail should not include 'secret' in HTML source if secrets are not discovered."""
    user = UserFactory()
    client.force_login(user)

    puzzle = FeederPuzzleFactory(
        title="This is a Puzzle",
        answer="FIRST ANSWER",
        secret_answer="FIRST SECRET ANSWER",
        available_at=timezone.now() - timezone.timedelta(days=1),
    )

    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    assert "secret" not in response.content.decode().lower()


def test_puzzle_detail_meta_note_displayed(client, settings):
    user = UserFactory()
    client.force_login(user)

    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)

    feeder = FeederPuzzleFactory(available_at=timezone.now() - timezone.timedelta(days=1))
    meta = MetaPuzzleFactory()
    secret_meta = SecretMetaPuzzleFactory()
    supermeta = SuperMetaPuzzleFactory()

    secret_meta_unlock(user)
    supermeta_unlock(user)

    # Meta puzzle shows meta note
    response = client.get(meta.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(id="meta-note")
    assert not soup.find(id="supermeta-note")

    # Secret meta puzzle shows meta note
    response = client.get(secret_meta.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(id="meta-note")
    assert not soup.find(id="supermeta-note")

    # Supermeta puzzle shows supermeta note
    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(id="supermeta-note")
    assert not soup.find(id="meta-note")

    # Feeder puzzle shows no notes
    response = client.get(feeder.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="meta-note")
    assert not soup.find(id="supermeta-note")


def test_puzzle_detail_secret_meta_post_flavortext(client):
    """Secret meta post-story content is shown only after solving the secret meta."""
    supermeta = SuperMetaPuzzleFactory()
    secret_meta = SecretMetaPuzzleFactory(
        answer="SECRET META ANSWER", post_story_content="This is post-story content."
    )
    # SecretMetaPuzzleFactory auto-prepends the answer to post_story_content.

    user = UserFactory()
    client.force_login(user)
    supermeta_unlock(user)

    # Before solving secret meta
    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="secret-meta-post-flavortext")
    assert secret_meta.answer not in response.content.decode()
    assert "This is post-story content." not in response.content.decode()

    # Now after solving secret meta
    guess_submit(puzzle=secret_meta, user=user, guess_text=secret_meta.answer)
    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    post_story_div = soup.find(id="secret-meta-post-flavortext")
    assert post_story_div
    assert secret_meta.answer in post_story_div.decode_contents()
    assert "This is post-story content." in post_story_div.decode_contents()

    # Solving supermeta should not remove it
    guess_submit(puzzle=supermeta, user=user, guess_text=supermeta.answer)
    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    post_story_div = soup.find(id="secret-meta-post-flavortext")
    assert post_story_div
    assert secret_meta.answer in post_story_div.decode_contents()
    assert "This is post-story content." in post_story_div.decode_contents()

    # Solving supermeta secret should remove it
    guess_submit(puzzle=supermeta, user=user, guess_text=supermeta.secret_answer)
    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    post_story_div = soup.find(id="secret-meta-post-flavortext")
    assert not post_story_div
    assert secret_meta.answer not in response.content.decode()
    assert "This is post-story content." not in response.content.decode()


def test_puzzle_detail_secret_meta_post_flavortext_hunt_ended(client, settings):
    """Secret meta post-story content is shown after hunt ended."""
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=5)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    supermeta = SuperMetaPuzzleFactory()
    secret_meta = SecretMetaPuzzleFactory(
        answer="SECRET META ANSWER", post_story_content="This is post-story content."
    )
    # SecretMetaPuzzleFactory auto-prepends the answer to post_story_content.

    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    post_story_div = soup.find(id="secret-meta-post-flavortext")
    assert post_story_div
    assert "Spoiler warning" in post_story_div.text
    assert secret_meta.title in post_story_div.decode_contents()
    assert secret_meta.get_absolute_url() in post_story_div.decode_contents()
    assert "SECRET META ANSWER" in post_story_div.decode_contents()
    assert "This is post-story content." in post_story_div.decode_contents()


def test_puzzle_detail_supermeta_victory_banners(client, settings):
    """Supermeta victory banners display correctly based on solve state."""
    supermeta = SuperMetaPuzzleFactory()

    user = UserFactory()
    client.force_login(user)
    supermeta_unlock(user)

    # Before solving supermeta
    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="victory-banner")
    assert not soup.find(id="secret-victory-banner")

    # After solving supermeta
    guess_submit(puzzle=supermeta, user=user, guess_text=supermeta.answer)
    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(id="victory-banner")
    assert not soup.find(id="secret-victory-banner")

    # After solving supermeta secret
    secret_meta_mark_solved(user)
    guess_submit(puzzle=supermeta, user=user, guess_text=supermeta.secret_answer)
    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(id="victory-banner")
    assert soup.find(id="secret-victory-banner")

    # Some other puzzle should not have either
    feeder = FeederPuzzleFactory()
    response = client.get(feeder.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="victory-banner")
    assert not soup.find(id="secret-victory-banner")

    # Post hunt, neither banner should appear
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=5)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)
    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="victory-banner")
    assert not soup.find(id="secret-victory-banner")


def test_puzzle_detail_meta_story_content(client, settings):
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)

    feeder = FeederPuzzleFactory(available_at=timezone.now() - timezone.timedelta(days=1))
    meta = MetaPuzzleFactory()
    secret_meta = SecretMetaPuzzleFactory()
    supermeta = SuperMetaPuzzleFactory()

    user = UserFactory()
    client.force_login(user)
    secret_meta_unlock(user)
    supermeta_unlock(user)

    # Feeder puzzle should not show story card
    response = client.get(feeder.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="story")

    # All meta type puzzles should show story card
    for puzzle in (meta, secret_meta, supermeta):
        response = client.get(puzzle.get_absolute_url())
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        story_card = soup.find(id="story")
        assert story_card
        assert "<!--STORY SECTION: PRE STORY CONTENT-->" in story_card.decode_contents()
        assert puzzle.render_pre_story_content() in story_card.decode_contents()
        assert "<!--STORY SECTION: POST STORY CONTENT-->" not in story_card.decode_contents()
        if not puzzle.is_supermeta:
            assert puzzle.render_post_story_content() not in story_card.decode_contents()

        # Now solve puzzle
        guess_submit(puzzle, user, puzzle.answer)
        response = client.get(puzzle.get_absolute_url())
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        story_card = soup.find(id="story")
        assert story_card
        assert "<!--STORY SECTION: PRE STORY CONTENT-->" in story_card.decode_contents()
        assert puzzle.render_pre_story_content() in story_card.decode_contents()
        if not puzzle.is_supermeta:
            assert "<!--STORY SECTION: POST STORY CONTENT-->" in story_card.decode_contents()
            assert puzzle.render_post_story_content() in story_card.decode_contents()
        else:
            assert "<!--STORY SECTION: POST STORY CONTENT-->" not in story_card.decode_contents()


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


def test_puzzle_detail_past_guesses(client):
    """Puzzle detail page shows past guesses partial on initial load."""
    puzzle = FeederPuzzleFactory(available_at=timezone.now() - timezone.timedelta(days=1))

    user = UserFactory()
    client.force_login(user)

    # Initially no guesses, should not show past guesses table
    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="past-guesses")

    # Now submit a guess and reload, should show past guesses table
    guess_submit(puzzle=puzzle, user=user, guess_text="TEST GUESS")
    response = client.get(puzzle.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(id="past-guesses")


def test_puzzle_past_guesses_auth(client):
    """Puzzle past guesses requires logged in user."""
    puzzle = FeederPuzzleFactory(available_at=timezone.now() - timezone.timedelta(days=1))

    url = reverse("puzzle_past_guesses_partial", args=[puzzle.slug])

    # Anonymous user is redirected to login
    response = client.get(url)
    assertRedirects(response, f"/accounts/login/?next={url}")

    # Logged in user can access
    user = UserFactory()
    client.force_login(user)
    response = client.get(url)
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(id="past-guesses")


def test_puzzle_past_guesses_not_available(client, settings):
    """Puzzle past guesses partial returns 404 if puzzle is not available yet."""
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    puzzles = [
        FeederPuzzleFactory(available_at=timezone.now() + timezone.timedelta(days=1)),
        MetaPuzzleFactory(available_at=timezone.now() + timezone.timedelta(days=1)),
        SecretMetaPuzzleFactory(available_at=timezone.now() + timezone.timedelta(days=1)),
        SuperMetaPuzzleFactory(available_at=timezone.now() + timezone.timedelta(days=1)),
    ]

    for puzzle in puzzles:
        url = reverse("puzzle_past_guesses_partial", args=[puzzle.slug])

        user = UserFactory()
        client.force_login(user)
        response = client.get(url)
        assert response.status_code == 404


def test_puzzle_past_guesses_pagination(client):
    """Puzzle past guesses partial paginates correctly."""
    puzzle = FeederPuzzleFactory(
        available_at=timezone.now() - timezone.timedelta(days=1), guess_limit_count=100
    )

    user = UserFactory()
    client.force_login(user)
    url = reverse("puzzle_past_guesses_partial", args=[puzzle.slug])

    class _GuessGenerator:
        def __init__(self):
            self.gen = self._guess_generator()
            self.guesses = []

        def __next__(self):
            out = next(self.gen)
            self.guesses.append(out)
            return out

        @staticmethod
        def _guess_generator():
            n = 1
            while True:
                for i in range(26):
                    letter = ascii_uppercase[i]
                    yield f"GUESS {' '.join([letter] * n)}"
                n += 1

    guess_generator = _GuessGenerator()

    # Submit 1 guess
    guess_submit(puzzle=puzzle, user=user, guess_text=next(guess_generator))
    assert len(guess_generator.guesses) == 1
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 1

    # First page should have 1 guess, pagination info should not be shown, no filler
    response = client.get(url)
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    container = soup.find(id="past-guesses")
    assert container.parent == soup
    assert container["data-page-number"] == "1"
    assert container["data-total-pages"] == "1"
    rows = soup.select("tr.guess-list-row")
    assert len(rows) == 1
    guess_rows = soup.select("tr.guess-list-row:not(.filler)")
    assert len(guess_rows) == 1
    filler_rows = soup.select("tr.guess-list-row.filler")
    assert len(filler_rows) == 0
    assert "GUESS A" in guess_rows[0].text
    pagination_div = soup.find(class_="pagination-container")
    assert not pagination_div

    # Submit 9 more guesses (10 total)
    for _ in range(9):
        guess_submit(puzzle=puzzle, user=user, guess_text=next(guess_generator))
    assert len(guess_generator.guesses) == 10
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 10
    # Still should be one page, no pagination info, no filler
    response = client.get(url)
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    container = soup.find(id="past-guesses")
    assert container.parent == soup
    assert container["data-page-number"] == "1"
    assert container["data-total-pages"] == "1"
    rows = soup.select("tr.guess-list-row")
    assert len(rows) == 10
    guess_rows = soup.select("tr.guess-list-row:not(.filler)")
    assert len(guess_rows) == 10
    filler_rows = soup.select("tr.guess-list-row.filler")
    assert len(filler_rows) == 0
    for i in range(10):
        # Answers should be in reverse order (most recent first)
        assert guess_generator.guesses[-(i + 1)] in guess_rows[i].text
    pagination_div = soup.find(class_="pagination-container")
    assert not pagination_div

    # Submit 1 more guess (11 total)
    guess_submit(puzzle=puzzle, user=user, guess_text=next(guess_generator))
    assert len(guess_generator.guesses) == 11
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 11
    # Now should be two pages, pagination info should be shown, filler rows should be present
    # Default should be first page
    response = client.get(url)
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    container = soup.find(id="past-guesses")
    assert container.parent == soup
    assert container["data-page-number"] == "1"
    assert container["data-total-pages"] == "2"
    rows = soup.select("tr.guess-list-row")
    assert len(rows) == 10
    guess_rows = soup.select("tr.guess-list-row:not(.filler)")
    assert len(guess_rows) == 10
    filler_rows = soup.select("tr.guess-list-row.filler")
    assert len(filler_rows) == 0
    for i in range(10):
        # Answers should be in reverse order (most recent first)
        assert guess_generator.guesses[-(i + 1)] in guess_rows[i].text
    pagination_div = soup.find(class_="pagination-container")
    assert pagination_div
    previous_button = pagination_div.find(class_="pagination-previous")
    assert previous_button.has_attr("disabled")
    next_button = pagination_div.find(class_="pagination-next")
    assert not next_button.has_attr("disabled")
    assert "page=2" in next_button["hx-get"]
    # Now get second page
    response = client.get(url + "?page=2")
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    container = soup.find(id="past-guesses")
    assert container.parent == soup
    assert container["data-page-number"] == "2"
    assert container["data-total-pages"] == "2"
    rows = soup.select("tr.guess-list-row")
    assert len(rows) == 10
    guess_rows = soup.select("tr.guess-list-row:not(.filler)")
    assert len(guess_rows) == 1
    filler_rows = soup.select("tr.guess-list-row.filler")
    assert len(filler_rows) == 9
    # The earliest guess should be on this page
    assert guess_generator.guesses[0] in guess_rows[0].text
    pagination_div = soup.find(class_="pagination-container")
    assert pagination_div
    previous_button = pagination_div.find(class_="pagination-previous")
    assert not previous_button.has_attr("disabled")
    assert "page=1" in previous_button["hx-get"]
    next_button = pagination_div.find(class_="pagination-next")
    assert next_button.has_attr("disabled")

    # Now submit 12 more guesses (23 total)
    for _ in range(12):
        guess_submit(puzzle=puzzle, user=user, guess_text=next(guess_generator))
    assert len(guess_generator.guesses) == 23
    assert Guess.objects.filter(puzzle=puzzle, user=user).count() == 23
    # Should now be 3 pages
    response = client.get(url)
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    container = soup.find(id="past-guesses")
    assert container.parent == soup
    assert container["data-page-number"] == "1"
    assert container["data-total-pages"] == "3"
    rows = soup.select("tr.guess-list-row")
    assert len(rows) == 10
    guess_rows = soup.select("tr.guess-list-row:not(.filler)")
    assert len(guess_rows) == 10
    filler_rows = soup.select("tr.guess-list-row.filler")
    assert len(filler_rows) == 0
    for i in range(10):
        # Answers should be in reverse order (most recent first)
        assert guess_generator.guesses[-(i + 1)] in guess_rows[i].text
    pagination_div = soup.find(class_="pagination-container")
    assert pagination_div
    previous_button = pagination_div.find(class_="pagination-previous")
    assert previous_button.has_attr("disabled")
    next_button = pagination_div.find(class_="pagination-next")
    assert not next_button.has_attr("disabled")
    assert "page=2" in next_button["hx-get"]
    # Get second page
    response = client.get(url + "?page=2")
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    container = soup.find(id="past-guesses")
    assert container.parent == soup
    assert container["data-page-number"] == "2"
    assert container["data-total-pages"] == "3"
    rows = soup.select("tr.guess-list-row")
    assert len(rows) == 10
    guess_rows = soup.select("tr.guess-list-row:not(.filler)")
    assert len(guess_rows) == 10
    filler_rows = soup.select("tr.guess-list-row.filler")
    assert len(filler_rows) == 0
    for i in range(10):
        # Answers should be in reverse order (most recent first)
        assert guess_generator.guesses[-(i + 11)] in guess_rows[i].text
    pagination_div = soup.find(class_="pagination-container")
    assert pagination_div
    previous_button = pagination_div.find(class_="pagination-previous")
    assert not previous_button.has_attr("disabled")
    assert "page=1" in previous_button["hx-get"]
    next_button = pagination_div.find(class_="pagination-next")
    assert not next_button.has_attr("disabled")
    assert "page=3" in next_button["hx-get"]
    # Get third page
    response = client.get(url + "?page=3")
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    container = soup.find(id="past-guesses")
    assert container.parent == soup
    assert container["data-page-number"] == "3"
    assert container["data-total-pages"] == "3"
    rows = soup.select("tr.guess-list-row")
    assert len(rows) == 10
    guess_rows = soup.select("tr.guess-list-row:not(.filler)")
    assert len(guess_rows) == 3
    filler_rows = soup.select("tr.guess-list-row.filler")
    assert len(filler_rows) == 7
    for i in range(3):
        # Answers should be in reverse order (most recent first)
        assert guess_generator.guesses[-(i + 21)] in guess_rows[i].text
    pagination_div = soup.find(class_="pagination-container")
    assert pagination_div
    previous_button = pagination_div.find(class_="pagination-previous")
    assert not previous_button.has_attr("disabled")
    assert "page=2" in previous_button["hx-get"]
    next_button = pagination_div.find(class_="pagination-next")
    assert next_button.has_attr("disabled")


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
    # django-template-partials does not support assertTemplateUsed
    # assertTemplateUsed(response, "puzzle_detail.html#guess_results")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 1
    assert "I AM GUESSING" in guess_rows[0].text
    assert "Incorrect" in guess_rows[0].text
    eval_message = soup.find(id="evaluation-message")
    assert "Incorrect" in eval_message.text
    assert response.headers["HX-Trigger"] == '{"guess-form:reset": true}'  # Reset form

    # Second incorrect guess
    response = client.post(puzzle.get_absolute_url(), data={"guess": "ANOTHER GUESS"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 2
    # django-template-partials does not support assertTemplateUsed
    # assertTemplateUsed(response, "puzzle_detail.html#guess_results")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 2
    assert "ANOTHER GUESS" in guess_rows[0].text
    assert "Incorrect" in guess_rows[0].text
    eval_message = soup.find(id="evaluation-message")
    assert "Incorrect" in eval_message.text
    assert response.headers["HX-Trigger"] == '{"guess-form:reset": true}'  # Reset form

    # Repeated guess
    response = client.post(puzzle.get_absolute_url(), data={"guess": "ANOTHER GUESS"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 2
    # django-template-partials does not support assertTemplateUsed
    # assertTemplateUsed(response, "puzzle_detail.html#guess_results")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 2
    eval_message = soup.find(id="evaluation-message")
    assert "already submitted" in eval_message.text
    assert "HX-Trigger" not in response.headers  # Don't reset form

    # Correct answer
    response = client.post(puzzle.get_absolute_url(), data={"guess": "FELIZ NAVIDAD"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 3
    # django-template-partials does not support assertTemplateUsed
    # assertTemplateUsed(response, "puzzle_detail.html#guess_results")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 3
    assert "FELIZ NAVIDAD" in guess_rows[0].text
    assert "Correct" in guess_rows[0].text
    eval_message = soup.find(id="evaluation-message")
    assert "Correct" in eval_message.text
    assert response.headers["HX-Trigger"] == '{"guess-form:reset": true}'  # Reset form


def test_puzzle_guess_submit_rate_limit_exceeded(client):
    puzzle = FeederPuzzleFactory(
        available_at=timezone.now() - timezone.timedelta(days=1),
        answer="FELIZ NAVIDAD",
        guess_limit_count=2,
        guess_limit_hours=1,
    )

    user = UserFactory()
    client.force_login(user)

    # First incorrect guess
    response = client.post(puzzle.get_absolute_url(), data={"guess": "I AM GUESSING"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 1

    # Second incorrect guess
    response = client.post(puzzle.get_absolute_url(), data={"guess": "ANOTHER GUESS"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 2
    # Rate limit exceeded on third guess
    response = client.post(puzzle.get_absolute_url(), data={"guess": "THIRD GUESS"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 2
    # django-template-partials does not support assertTemplateUsed
    # assertTemplateUsed(response, "puzzle_detail.html#guess_results")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 2
    eval_message = soup.find(id="evaluation-message")
    assert "You have exceeded your guess limit" in eval_message.text
    assert "HX-Trigger" not in response.headers  # Don't reset form


def test_puzzle_guess_submit_nonalpha_only(client):
    puzzle = FeederPuzzleFactory(
        available_at=timezone.now() - timezone.timedelta(days=1),
        answer="FELIZ NAVIDAD",
    )

    user = UserFactory()
    client.force_login(user)

    response = client.post(puzzle.get_absolute_url(), data={"guess": "!!!"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 0
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    eval_message = soup.find(id="evaluation-message")
    assert eval_message is not None
    assert "Guesses should be alphabetic characters." in eval_message.text
    assert "HX-Trigger" not in response.headers  # Don't reset form

    response = client.post(puzzle.get_absolute_url(), data={"guess": "1234"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 0
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    eval_message = soup.find(id="evaluation-message")
    assert eval_message is not None
    assert "Guesses should be alphabetic characters." in eval_message.text
    assert "HX-Trigger" not in response.headers  # Don't reset form


def test_puzzle_guess_submit_invalid_form(client):
    puzzle = FeederPuzzleFactory(
        available_at=timezone.now() - timezone.timedelta(days=1),
        answer="FELIZ NAVIDAD",
    )

    user = UserFactory()
    client.force_login(user)

    response = client.post(puzzle.get_absolute_url(), data={"guess": ""})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 0
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    eval_message = soup.find(id="evaluation-message")
    assert eval_message is not None
    assert "Guesses should not be empty." in eval_message.text
    assert "HX-Trigger" not in response.headers  # Don't reset form

    response = client.post(puzzle.get_absolute_url(), data={"guess": "    "})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 0
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    eval_message = soup.find(id="evaluation-message")
    assert eval_message is not None
    assert "Guesses should not be empty." in eval_message.text
    assert "HX-Trigger" not in response.headers  # Don't reset form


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
    # django-template-partials does not support assertTemplateUsed
    # assertTemplateUsed(response, "puzzle_detail.html#guess_results")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 1
    assert "I AM GUESSING" in guess_rows[0].text
    assert "Incorrect" in guess_rows[0].text
    eval_message = soup.find(id="evaluation-message")
    assert "Incorrect" in eval_message.text
    assert response.headers["HX-Trigger"] == '{"guess-form:reset": true}'  # Reset form

    # Intermediate answer guess
    response = client.post(puzzle.get_absolute_url(), data={"guess": "SNOWFLAKE"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 2
    # django-template-partials does not support assertTemplateUsed
    # assertTemplateUsed(response, "puzzle_detail.html#guess_results")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 2
    assert "SNOWFLAKE" in guess_rows[0].text
    assert "Intermediate answer" in guess_rows[0].text
    eval_message = soup.find(id="evaluation-message")
    assert "intermediate" in eval_message.text
    assert response.headers["HX-Trigger"] == '{"guess-form:reset": true}'  # Reset form

    # Intermediate answer guess with override label
    response = client.post(puzzle.get_absolute_url(), data={"guess": "JINGLE BELLS"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 3
    # django-template-partials does not support assertTemplateUsed
    # assertTemplateUsed(response, "puzzle_detail.html#guess_results")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 3
    assert "JINGLE BELLS" in guess_rows[0].text
    assert "Jingle all the way" in guess_rows[0].text
    eval_message = soup.find(id="evaluation-message")
    assert "intermediate" in eval_message.text
    assert response.headers["HX-Trigger"] == '{"guess-form:reset": true}'  # Reset form

    # Intermediate answer guess with override message
    response = client.post(puzzle.get_absolute_url(), data={"guess": "LET IT GO"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 4
    # django-template-partials does not support assertTemplateUsed
    # assertTemplateUsed(response, "puzzle_detail.html#guess_results")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 4
    assert "LET IT GO" in guess_rows[0].text
    assert "Intermediate answer" in guess_rows[0].text
    eval_message = soup.find(id="evaluation-message")
    assert "Can't hold it back anymore" in eval_message.text
    assert response.headers["HX-Trigger"] == '{"guess-form:reset": true}'  # Reset form

    # Correct answer
    response = client.post(puzzle.get_absolute_url(), data={"guess": "FELIZ NAVIDAD"})
    assert response.status_code == 200
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 5
    # django-template-partials does not support assertTemplateUsed
    # assertTemplateUsed(response, "puzzle_detail.html#guess_results")
    assertTemplateNotUsed(response, "puzzle_detail.html")
    soup = BeautifulSoup(response.content, "html.parser")
    guess_rows = soup.find_all("tr", class_="guess-list-row")
    assert len(guess_rows) == 5
    assert "FELIZ NAVIDAD" in guess_rows[0].text
    assert "Correct" in guess_rows[0].text
    eval_message = soup.find(id="evaluation-message")
    assert "Correct" in eval_message.text
    assert response.headers["HX-Trigger"] == '{"guess-form:reset": true}'  # Reset form


def test_puzzle_guess_submit_post_story_content(client, settings):
    """Meta, secret meta, and supermeta puzzles should have post-story content for correct guess"""
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)

    feeder = FeederPuzzleFactory(available_at=timezone.now() - timezone.timedelta(days=1))
    meta = MetaPuzzleFactory()
    secret_meta = SecretMetaPuzzleFactory()

    user = UserFactory()
    client.force_login(user)
    secret_meta_unlock(user)
    supermeta_unlock(user)

    # Feeder should not have post-story content
    response = client.post(feeder.get_absolute_url(), data={"guess": feeder.answer})
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="evaluation-post-story")

    for puzzle in (meta, secret_meta):
        # Wrong answer, should not appear
        response = client.post(puzzle.get_absolute_url(), data={"guess": "WRONG ANSWER"})
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        assert not soup.find(id="evaluation-post-story")

        # Correct answer, should appear
        response = client.post(puzzle.get_absolute_url(), data={"guess": puzzle.answer})
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        post_story = soup.find(id="evaluation-post-story")
        assert post_story
        assert puzzle.render_post_story_content() in post_story.decode_contents()


def test_puzzle_guess_submit_discover_secrets(client):
    """Submitting a secret answer for the first time should give appropriate message."""
    puzzle = FeederPuzzleFactory(
        available_at=timezone.now() - timezone.timedelta(days=1),
        answer="BORING ANSWER",
        secret_answer="TOP SECRET",
    )

    user = UserFactory()
    puzzle_state = user.puzzle_state
    client.force_login(user)

    # Normal answer, no secret discovered message
    response = client.post(puzzle.get_absolute_url(), data={"guess": "BORING ANSWER"})
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="secret-discovered-message")
    puzzle_state.refresh_from_db()
    assert not puzzle_state.has_discovered_secrets
    # Make a request to see if notification shows up
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="notification-discovered-secrets")

    # Secret answer, should have secret discovered message
    response = client.post(puzzle.get_absolute_url(), data={"guess": "TOP SECRET"})
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(id="secret-discovered-message")
    puzzle_state.refresh_from_db()
    assert puzzle_state.has_discovered_secrets
    # Make a request to see if notification shows up
    response = client.get(reverse("puzzle_list"))
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(id="notification-discovered-secrets")


def test_puzzle_guess_submit_unlock_secret_meta(client):
    """Solving enough puzzles to unlock secret meta should give appropriate notification about
    secret meta unlock."""
    puzzles = [
        FeederPuzzleFactory(secret_answer=f"SECRET ANSWER {ascii_uppercase[i]}")
        for i in range(SECRET_META_UNLOCK_SOLVE_COUNT + 1)
    ]
    SecretMetaPuzzleFactory()

    user = UserFactory()
    client.force_login(user)
    for i, puzzle in enumerate(puzzles):
        # Submit secret answer
        response = client.post(puzzle.get_absolute_url(), data={"guess": puzzle.secret_answer})
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        if i == 0:
            # First secret puzzle solved, discover secret message only
            assert not soup.find(id="secret-meta-unlocked-message")
            # Load a page to check for notification
            response = client.get(reverse("puzzle_list"))
            assert response.status_code == 200
            soup = BeautifulSoup(response.content, "html.parser")
            assert not soup.find(id="notification-loading-secret-meta-unlocked")
        elif i < SECRET_META_UNLOCK_SOLVE_COUNT - 1:
            # Not enough puzzles solved yet, no secret meta unlocked message
            assert not soup.find(id="secret-meta-unlocked-message")
            # Load a page to check for notification
            response = client.get(reverse("puzzle_list"))
            assert response.status_code == 200
            soup = BeautifulSoup(response.content, "html.parser")
            assert not soup.find(id="notification-loading-secret-meta-unlocked")
        elif i == SECRET_META_UNLOCK_SOLVE_COUNT - 1:
            # Enough puzzles solved, should have secret meta unlocked message
            assert soup.find(id="secret-meta-unlocked-message")
            # Load a page to check for notification
            response = client.get(reverse("puzzle_list"))
            assert response.status_code == 200
            soup = BeautifulSoup(response.content, "html.parser")
            assert soup.find(id="notification-loading-secret-meta-unlocked")
        else:
            # Further puzzles solved, no additional secret meta unlocked message
            assert not soup.find(id="secret-meta-unlocked-message")


def test_puzzle_guess_submit_unlock_supermeta(client, settings):
    """Solving all meta puzzles should give appropriate supermeta unlocked message."""
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)

    metas = [MetaPuzzleFactory() for _ in range(SUPERMETA_UNLOCK_META_SOLVE_COUNT)]
    SuperMetaPuzzleFactory()

    user = UserFactory()
    client.force_login(user)
    for i, meta in enumerate(metas):
        # Solve meta
        response = client.post(meta.get_absolute_url(), data={"guess": meta.answer})
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        if i < 3:
            # Not all metas solved yet, no supermeta unlocked message
            assert not soup.find(id="supermeta-unlocked-message")
            # Load a page to check for notification
            response = client.get(reverse("puzzle_list"))
            assert response.status_code == 200
            soup = BeautifulSoup(response.content, "html.parser")
            assert not soup.find(id="notification-loading-supermeta-unlocked")
        else:
            # All metas solved, should have supermeta unlocked message
            assert soup.find(id="supermeta-unlocked-message")
            # Load a page to check for notification
            response = client.get(reverse("puzzle_list"))
            assert response.status_code == 200
            soup = BeautifulSoup(response.content, "html.parser")
            assert soup.find(id="notification-loading-supermeta-unlocked")


def test_puzzle_guess_submit_solved_supermeta(client, settings):
    """Submitting correct guess on already solved supermeta should not show post-story content
    again."""
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)

    supermeta = SuperMetaPuzzleFactory()

    user = UserFactory()
    supermeta_unlock(user)
    client.force_login(user)

    # Correct guess should show victory message
    response = client.post(supermeta.get_absolute_url(), data={"guess": supermeta.answer})
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(id="supermeta-solved-message")
    assert not soup.find(id="supermeta-secret-solved-message")

    # Secret answer guess should show secret victory message
    secret_meta_mark_solved(user)
    response = client.post(supermeta.get_absolute_url(), data={"guess": supermeta.secret_answer})
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(id="supermeta-secret-solved-message")
    assert not soup.find(id="supermeta-solved-message")

    # Some other puzzle should not show either
    feeder = FeederPuzzleFactory(
        available_at=timezone.now() - timezone.timedelta(days=1),
        secret_answer="TOP SECRET FEEDER ANSWER",
    )
    response = client.post(feeder.get_absolute_url(), data={"guess": feeder.answer})
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="supermeta-secret-solved-message")
    assert not soup.find(id="supermeta-solved-message")
    response = client.post(feeder.get_absolute_url(), data={"guess": feeder.secret_answer})
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find(id="supermeta-secret-solved-message")
    assert not soup.find(id="supermeta-solved-message")


def test_puzzle_guess_submit_exception(client, monkeypatch):
    """Test that an exception during guess submission is handled gracefully."""
    puzzle = FeederPuzzleFactory(
        available_at=timezone.now() - timezone.timedelta(days=1),
        answer="FELIZ NAVIDAD",
    )

    user = UserFactory()
    client.force_login(user)

    # Patch the guess evaluation function to raise an exception
    def _raise_exception(*args, **kwargs):
        raise ValueError("Simulated exception during guess evaluation")

    monkeypatch.setattr(
        "huntsite.puzzles.views.puzzle_services.guess_submit",
        _raise_exception,
    )

    # Submit a guess, should handle exception gracefully
    response = client.post(puzzle.get_absolute_url(), data={"guess": "I AM GUESSING"})
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    eval_message = soup.find(id="evaluation-message")
    assert "Sorry, something went wrong with the answer checker!" in eval_message.text
    # No guess should be recorded
    assert guess_list_for_puzzle_and_user(puzzle=puzzle, user=user).count() == 0
    assert "HX-Trigger" not in response.headers  # Don't reset form


def test_puzzle_detail_hunt_ended(settings):
    """After hunt is ended, puzzle detail view shows solves and solution link to all users."""
    # Set up puzzle
    puzzle = FeederPuzzleFactory(available_at=timezone.now() - timezone.timedelta(days=1))
    # Set up users
    anon_client = Client()
    user = UserFactory()
    user_client = Client()
    user_client.force_login(user)

    team = UserFactory()
    guess_submit(puzzle=puzzle, user=team, guess_text=puzzle.answer + "WRONG ANSWER")
    guess_submit(puzzle=puzzle, user=team, guess_text=puzzle.answer + "ANOTHER WRONG ANSWER")
    guess_submit(puzzle=puzzle, user=team, guess_text=puzzle.answer + "YET ANOTHER WRONG ANSWER")
    guess_submit(puzzle=puzzle, user=team, guess_text=puzzle.answer)

    # Hunt state is ended
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    # Both users can access puzzle detail page
    for client in (anon_client, user_client):
        response = client.get(puzzle.get_absolute_url())
        assert response.status_code == 200
        assert puzzle.title in response.content.decode()
        assert "Solves: 1" in response.content.decode()
        assert puzzle.get_solution_absolute_url() in response.content.decode()


def test_puzzle_detail_hunt_ended_story_content(client, settings):
    """After hunt is ended, puzzle detail view shows post-story content to all users."""
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)
    meta = MetaPuzzleFactory()
    secret_meta = SecretMetaPuzzleFactory()
    supermeta = SuperMetaPuzzleFactory()

    for puzzle in (meta, secret_meta):
        response = client.get(puzzle.get_absolute_url())
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        story_content = soup.find(id="story")
        assert (
            "<!--STORY SECTION: POST STORY CONTENT | META | POST-HUNT-->" in story_content.decode()
        )
        assert "Spoiler warning" in story_content.decode()

    # Supermeta
    response = client.get(supermeta.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    story_content = soup.find(id="story")
    assert (
        "<!--STORY SECTION: POST STORY CONTENT | SUPERMETA | POST-HUNT-->"
        in story_content.decode()
    )
    assert "Spoiler warning" in story_content.decode()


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


def test_secret_discord_server_link(client, settings):
    """Test that secret Discord server link appears appropriately."""
    feeder = FeederPuzzleFactory(available_at=timezone.now() - timezone.timedelta(days=1))
    meta = MetaPuzzleFactory()
    supermeta = SuperMetaPuzzleFactory()
    secret_meta = SecretMetaPuzzleFactory()

    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    settings.DISCORD_SECRET_SERVER_LINK = "https://secret-discord.adventhunt.com/"

    team = UserFactory()
    supermeta_unlock(team)
    client.force_login(team)

    # No secret Discord link on other puzzles
    for puzzle in (feeder, meta, supermeta):
        response = client.get(puzzle.get_absolute_url())
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        assert not soup.find(id="secret-discord-note")
        assert "secret-discord.adventhunt.com" not in response.content.decode()

    # Unlock secret meta, still should not be on other puzzle pages
    secret_meta_unlock(team)
    for puzzle in (feeder, meta, supermeta):
        response = client.get(puzzle.get_absolute_url())
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        assert not soup.find(id="secret-discord-note")
        assert "secret-discord.adventhunt.com" not in response.content.decode()

    # Secret Discord link on secret meta puzzle
    response = client.get(secret_meta.get_absolute_url())
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    secret_note = soup.find(id="secret-discord-note")
    assert secret_note
    assert "secret-discord.adventhunt.com" in secret_note.decode_contents()

    # Now set DISCORD_SECRET_SERVER_LINK to None, should not appear anywhere
    settings.DISCORD_SECRET_SERVER_LINK = None
    for puzzle in (feeder, meta, supermeta, secret_meta):
        response = client.get(puzzle.get_absolute_url())
        assert response.status_code == 200
        soup = BeautifulSoup(response.content, "html.parser")
        assert not soup.find(id="secret-discord-note")
        assert "secret-discord.adventhunt.com" not in response.content.decode()
