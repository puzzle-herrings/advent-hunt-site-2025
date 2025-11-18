from django_cf_turnstile.fields import TurnstileCaptchaField
from django_cf_turnstile.widgets import TurnstileImplicitWidget
import pytest

from huntsite.users.forms import SignupForm, TeamProfileUpdateForm

pytestmark = pytest.mark.django_db


def test_signup_form_has_turnstile_field_when_enabled(settings):
    settings.CF_TURNSTILE_ENABLE = False

    form = SignupForm()
    assert "cf_turnstile" not in form.fields

    settings.CF_TURNSTILE_ENABLE = True

    form = SignupForm()
    assert "cf_turnstile" in form.fields
    field = form.fields["cf_turnstile"]
    assert isinstance(field, TurnstileCaptchaField)
    assert isinstance(field.widget, TurnstileImplicitWidget)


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
