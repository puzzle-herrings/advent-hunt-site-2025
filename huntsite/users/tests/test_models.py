from django.core.exceptions import ValidationError
from django.db import IntegrityError
import pytest

from huntsite.users.factories import UserFactory
from huntsite.users.models import (
    User,
    normalize_team_name,
    validate_team_name,
)

pytestmark = pytest.mark.django_db


def test_normalize_team_name():
    # Leading and trailing spaces
    input_name = "  Leading/Trailing Spaces  "
    normalized, compare_key = normalize_team_name(input_name)
    assert normalized == "Leading/Trailing Spaces"
    assert compare_key == "leading/trailing spaces"

    # No break spaces
    input_name = "No\u00a0Break\u00a0Space"
    normalized, compare_key = normalize_team_name(input_name)
    assert normalized == "No Break Space"
    assert compare_key == "no break space"

    # Multiple internal spaces
    input_name = "Multiple   Spaces"
    normalized, compare_key = normalize_team_name(input_name)
    assert normalized == "Multiple   Spaces"
    assert compare_key == "multiple spaces"


def test_team_name_validation():
    valid_name = "Valid Team Name"
    assert valid_name == validate_team_name(valid_name)

    with pytest.raises(ValidationError):
        validate_team_name("Invalid\u200bName")  # Zero-width space

    with pytest.raises(ValidationError):
        validate_team_name("Invalid\u0000Name")  # C0 control character

    with pytest.raises(ValidationError):
        validate_team_name("Invalid\u0001Name")  # C0 control character


def test_user_model_team_name_cleaning():
    user = UserFactory()

    # Test normalization
    user.team_name = "  Team   \u3000Name "
    user.full_clean()
    user.save()
    user.refresh_from_db()
    assert user.team_name == "Team    Name"
    assert user.team_name_compare == "team name"

    # Test validation
    with pytest.raises(ValidationError):
        user.team_name = "Invalid\u2060Name"
        user.full_clean()


def test_team_name_compare_uniqueness():
    user = UserFactory(team_name="team name")
    assert user.team_name_compare == "team name"
    # Should resolve to different compare key
    new_user = UserFactory.build(team_name="Team Nameee")
    new_user.full_clean()
    new_user.save()
    # Should resolve to same compare key
    with pytest.raises(IntegrityError):
        new_user = UserFactory.build(team_name="Team   \u3000Name")
        new_user.full_clean()
        new_user.save()


def test_participants_user_manager():
    assert User.objects.count() == 0
    assert User.participants.count() == 0

    normal_user = UserFactory(username="normie")
    UserFactory(username="admin", is_staff=True, is_superuser=True)
    UserFactory(username="tester", is_tester=True)
    UserFactory(username="organizer", is_organizer=True)

    assert User.objects.count() == 4
    assert User.participants.count() == 1
    assert User.participants.first() == normal_user


def test_staff_sets_privileged_flags():
    u = UserFactory(is_staff=True)
    u.refresh_from_db()
    assert u.is_staff is True
    assert u.is_tester is True
    assert u.is_organizer is True
