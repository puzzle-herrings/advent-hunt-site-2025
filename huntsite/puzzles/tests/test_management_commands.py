from django.core.management import call_command
import pytest

from huntsite.puzzles.models import Puzzle, PuzzleType

pytestmark = pytest.mark.django_db


def test_create_demo_data():
    assert Puzzle.objects.count() == 0
    call_command("seed_puzzles")
    assert Puzzle.objects.filter(puzzle_type=PuzzleType.FEEDER).count() == 24
    assert Puzzle.objects.filter(puzzle_type=PuzzleType.META).count() == 4
    assert Puzzle.objects.filter(puzzle_type=PuzzleType.SECRET_META).count() == 1
    assert Puzzle.objects.filter(puzzle_type=PuzzleType.SUPERMETA).count() == 1
