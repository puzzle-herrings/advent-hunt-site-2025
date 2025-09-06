import pytest

from huntsite.users.forms import TeamProfileUpdateForm

pytestmark = pytest.mark.django_db


def test_team_profile_update_form_team_name_validation():
    """Test that the TeamProfileUpdateForm properly validates team names against banned
    characters."""
    # U+200B ZERO WIDTH SPACE should be rejected by the field validator
    data = {"team_name": "Bad\u200bName", "members": ""}
    form = TeamProfileUpdateForm(data=data)

    assert not form.is_valid()
    assert "team_name" in form.errors
    # Error message should mention the banned codepoint
    assert any("U+200B" in msg for msg in form.errors["team_name"])
