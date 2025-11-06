from unittest.mock import Mock

from huntsite.organizers.services import post_message_to_discord


def test_post_message_to_discord(settings, monkeypatch):
    """Using post_message_to_discord should run without error."""
    RETURN_VALUE = object()
    mock_execute = Mock(return_value=RETURN_VALUE)
    monkeypatch.setattr(
        "huntsite.organizers.services.DiscordWebhook.execute",
        mock_execute,
    )
    settings.ORGANIZERS_DISCORD_WEBHOOK_URL = "https://localhost:9999/fake-webhook-url"
    future = post_message_to_discord("Test message")
    result = future.result(timeout=2)  # Wait for the async call to complete
    assert mock_execute.called
    assert result == RETURN_VALUE
