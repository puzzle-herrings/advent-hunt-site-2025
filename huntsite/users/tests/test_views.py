from unittest.mock import Mock

from django.core.exceptions import ValidationError
from django.urls import reverse
import pytest

from huntsite.users.factories import UserFactory
from huntsite.users.models import TEAM_NAME_MAX_LENGTH, User

pytestmark = pytest.mark.django_db


def test_signup_turnstile_rendering(client, settings):
    """Test that the signup form includes the Turnstile field when enabled."""
    # Disable Turnstile
    settings.CF_TURNSTILE_ENABLE = False
    response = client.get(reverse("account_signup"))
    assert response.status_code == 200
    assert "cf_turnstile" not in response.content.decode()
    assert "https://challenges.cloudflare.com" not in response.content.decode()

    # Enable Turnstile
    settings.CF_TURNSTILE_ENABLE = True

    response = client.get(reverse("account_signup"))
    assert response.status_code == 200
    assert "cf_turnstile" in response.content.decode()
    assert "https://challenges.cloudflare.com" in response.content.decode()


def test_signup(client, settings):
    """Normal signup under normal conditions (no Turnstile)."""

    # No Turnstile
    settings.CF_TURNSTILE_ENABLE = False

    response = client.post(
        reverse("account_signup"),
        data={
            "email": "foo@example.com",
            "username": "foo",
            "team_name": "Team Foo",
            "password1": "foobadoo123!",
            "password2": "foobadoo123!",
        },
    )
    assert response.status_code == 302

    assert User.objects.count() == 1
    user = User.objects.first()
    assert user.email == "foo@example.com"
    assert user.username == "foo"
    assert user.team_name == "Team Foo"


def test_signup_turnstile_success(client, settings, monkeypatch):
    """Test that signup works with Turnstile enabled."""
    settings.CF_TURNSTILE_ENABLE = True

    mock_cf_turnstile_validate = Mock()
    monkeypatch.setattr(
        "django_cf_turnstile.fields.TurnstileCaptchaField.validate",
        mock_cf_turnstile_validate,
    )

    response = client.post(
        reverse("account_signup"),
        data={
            "email": "foo@example.com",
            "username": "foo",
            "team_name": "Team Foo",
            "password1": "foobadoo123!",
            "password2": "foobadoo123!",
            "cf_turnstile": "pass",  # Simulate passing the captcha
        },
    )
    assert response.status_code == 302

    assert mock_cf_turnstile_validate.called

    assert User.objects.count() == 1
    user = User.objects.first()
    assert user.email == "foo@example.com"
    assert user.username == "foo"
    assert user.team_name == "Team Foo"


def test_signup_team_name_errors(client):
    base_data = {
        "email": "foo@example.com",
        "username": "foo",
        "team_name": "Team Foo",
        "password1": "foobadoo123!",
        "password2": "foobadoo123!",
    }
    # Too long
    team_name = "a" * 200
    response = client.post(
        reverse("account_signup"),
        data=base_data | {"team_name": team_name},
    )
    assert response.status_code == 200
    assert response.context["form"].errors["team_name"] == [
        f"Ensure this value has at most {TEAM_NAME_MAX_LENGTH} characters (it has 200)."
    ]

    assert User.objects.count() == 0

    # Is blank
    team_name = ""
    response = client.post(
        reverse("account_signup"),
        data=base_data | {"team_name": team_name},
    )
    assert response.status_code == 200
    assert response.context["form"].errors["team_name"] == ["This field is required."]

    assert User.objects.count() == 0

    # Is only whitespace
    team_name = "     "
    response = client.post(
        reverse("account_signup"),
        data=base_data | {"team_name": team_name},
    )
    assert response.status_code == 200
    assert response.context["form"].errors["team_name"] == ["This field is required."]

    assert User.objects.count() == 0

    # Contains banned codepoint
    team_name = "Bad\u200bName"
    response = client.post(
        reverse("account_signup"),
        data=base_data | {"team_name": team_name},
    )
    assert response.status_code == 200
    assert response.context["form"].errors["team_name"] == [
        "Team name contains disallowed characters: U+200B"
    ]
    assert User.objects.count() == 0

    # User already exists with the same team name
    UserFactory(team_name="Existing Team Name")
    assert User.objects.count() == 1

    team_name = "Existing Team Name"
    response = client.post(
        reverse("account_signup"),
        data=base_data | {"team_name": team_name},
    )
    assert response.status_code == 200
    assert response.context["form"].errors["team_name"] == [
        "A team with that name already exists."
    ]
    assert User.objects.count() == 1

    # User already exists with the same team name compare key
    team_name = "Existing    Team Name"
    response = client.post(
        reverse("account_signup"),
        data=base_data | {"team_name": team_name},
    )
    assert response.status_code == 200
    assert response.context["form"].errors["team_name"] == [
        "A team with that name already exists."
    ]
    assert User.objects.count() == 1


def test_signup_turnstile_failure(client, settings, monkeypatch):
    """Test that signup fails when Turnstile validation fails."""
    settings.CF_TURNSTILE_ENABLE = True

    mock_cf_turnstile_validate = Mock()
    mock_cf_turnstile_validate.side_effect = ValidationError("Turnstile validation failed")
    monkeypatch.setattr(
        "django_cf_turnstile.fields.TurnstileCaptchaField.validate",
        mock_cf_turnstile_validate,
    )

    response = client.post(
        reverse("account_signup"),
        data={
            "email": "foo@example.com",
            "username": "foo",
            "team_name": "Team Foo",
            "password1": "foobadoo123!",
            "password2": "foobadoo123!",
            "cf_turnstile": "fail",  # Simulate failing the captcha
        },
    )
    assert response.status_code == 200
    assert response.context["form"].errors["cf_turnstile"] == ["Turnstile validation failed"]

    assert User.objects.count() == 0


def test_signup_team_name_duplicate(client):
    team_name = "Cool Team Name"
    UserFactory(team_name=team_name)

    response = client.post(
        reverse("account_signup"),
        data={
            "email": "foo@example.com",
            "username": "foo",
            "team_name": team_name,
            "password1": "foobadoo123!",
            "password2": "foobadoo123!",
        },
    )
    assert response.status_code == 200
    assert response.context["form"].errors["team_name"] == [
        "A team with that name already exists."
    ]


def test_profile_update(client):
    user = UserFactory(team_name="Old Team Name")
    client.force_login(user)

    response = client.post(
        reverse("account_manage"),
        data={"team_name": "New Team Name", "members": "Someone, Someone Else"},
    )
    assert response.status_code == 200
    assert response.context["form"].errors == {}
    assert "Profile updated successfully" in response.content.decode()
    user.refresh_from_db()
    assert user.team_name == "New Team Name"
    assert user.profile.members == "Someone, Someone Else"

    # Try to set team name to blank, should error
    response = client.post(
        reverse("account_manage"),
        data={"team_name": "", "members": "Someone, Someone Else"},
    )
    assert response.status_code == 200
    assert response.context["form"].errors == {"team_name": ["This field is required."]}

    # Try to set team name too long, should error
    team_name = "a" * 200
    response = client.post(
        reverse("account_manage"),
        data={"team_name": team_name, "members": "Someone, Someone Else"},
    )
    assert response.status_code == 200
    assert response.context["form"].errors == {
        "team_name": [
            f"Ensure this value has at most {TEAM_NAME_MAX_LENGTH} characters (it has 200)."
        ]
    }

    # Try to use a banned codepoint, should error
    team_name = "Bad\u200bName"
    response = client.post(
        reverse("account_manage"),
        data={"team_name": team_name, "members": "Someone, Someone Else"},
    )
    assert response.status_code == 200
    assert response.context["form"].errors == {
        "team_name": ["Team name contains disallowed characters: U+200B"]
    }

    # Try to use a duplicate team name, should error
    UserFactory(team_name="Duplicate Team Name")
    response = client.post(
        reverse("account_manage"),
        data={"team_name": "Duplicate Team Name", "members": "Someone, Someone Else"},
    )
    assert response.status_code == 200
    assert response.context["form"].errors == {
        "team_name": ["A team with that name already exists."]
    }

    # Try to use a duplicate team name by compare key, should error
    response = client.post(
        reverse("account_manage"),
        data={"team_name": "Duplicate    Team Name", "members": "Someone, Someone Else"},
    )
    assert response.status_code == 200
    assert response.context["form"].errors == {
        "team_name": ["A team with that name already exists."]
    }


def test_username_update(client):
    user = UserFactory(username="oldusername", team_name="Old Team Name")
    client.force_login(user)

    response = client.post(reverse("account_username"), data={"username": "newusername"})
    assert response.status_code == 200
    assert response.context["form"].errors == {}
    assert "Username updated successfully" in response.content.decode()

    user.refresh_from_db()
    assert user.username == "newusername"
    assert user.team_name == "Old Team Name"
