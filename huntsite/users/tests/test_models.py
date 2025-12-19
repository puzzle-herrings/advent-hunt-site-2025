from django.contrib.auth.models import AnonymousUser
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
    valid_name = "Peppermint Herrings 🎏"
    assert valid_name == validate_team_name(valid_name)

    with pytest.raises(ValidationError):
        validate_team_name("Invalid\u200bName")  # Zero-width space

    with pytest.raises(ValidationError):
        validate_team_name("Invalid\u0000Name")  # C0 control character

    with pytest.raises(ValidationError):
        validate_team_name("Invalid\u0001Name")  # C0 control character

    with pytest.raises(ValidationError):
        validate_team_name("🎊 Invalid")  # Completion achievement character

    with pytest.raises(ValidationError):
        validate_team_name("Invalid ⭐")  # Secret ending achievement character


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


def test_staff_sets_privileged_flags():
    u = UserFactory(is_staff=True)
    u.refresh_from_db()
    assert u.is_staff is True
    assert u.is_tester is True
    assert u.is_organizer is True


def test_generated_field_is_participant():
    assert UserFactory().is_participant is True
    assert not UserFactory(is_tester=True).is_participant
    assert not UserFactory(was_tester=True).is_participant
    assert not UserFactory(is_organizer=True).is_participant
    assert not UserFactory(is_staff=True).is_participant
    assert not UserFactory(is_superuser=True).is_participant
    assert not UserFactory(is_active=False).is_participant


def test_queryset_method_filter_participants_or_user():
    participant_user = UserFactory()
    non_participant_user = UserFactory(is_tester=True)

    qs = User.objects.all()

    # Test filtering for anonymous user
    result_qs = qs.filter_participants_or_user(AnonymousUser())
    assert participant_user in result_qs
    assert non_participant_user not in result_qs

    # Test filtering for participant user
    result_qs = qs.filter_participants_or_user(participant_user)
    assert participant_user in result_qs
    assert non_participant_user not in result_qs

    # Test filtering for non-participant user
    result_qs = qs.filter_participants_or_user(non_participant_user)
    assert participant_user in result_qs
    assert non_participant_user in result_qs
