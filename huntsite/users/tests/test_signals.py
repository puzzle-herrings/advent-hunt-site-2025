from unittest.mock import Mock

from django.contrib.auth import get_user_model
import pytest

pytestmark = pytest.mark.django_db


@pytest.mark.django_db(transaction=True)
def test_team_profile_creation_on_user_creation():
    User = get_user_model()
    user = User.objects.create_user(
        username="testuser", password="testpass", team_name="Test Team"
    )
    user.refresh_from_db()
    assert hasattr(user, "profile")
    assert user.profile.user == user


@pytest.mark.django_db(transaction=True)
def test_new_user_registration_organizers_discord_notification(settings, monkeypatch):
    NotificationType = settings.ENUM_NOTIFICATION_TYPE
    settings.ORGANIZERS_DISCORD_WEBHOOK_URL = "https://localhost:9999/fake-webhook-url"
    settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED = True
    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificationType.NEW_USERS]

    mock_post_message_to_discord = Mock()
    monkeypatch.setattr(
        "huntsite.organizers.services.post_message_to_discord",
        mock_post_message_to_discord,
    )

    User = get_user_model()
    User.objects.create_user(
        username="discorduser", password="discordpass", team_name="Discord Team"
    )

    assert mock_post_message_to_discord.called
