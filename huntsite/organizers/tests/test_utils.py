from huntsite.organizers.utils import (
    should_notify_guesses,
    should_notify_solves,
    should_notify_unlocks,
)


def test_should_notify_guesses(settings):
    NotificatonType = settings.ENUM_NOTIFICATION_TYPE

    settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED = True
    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificatonType.GUESSES]
    assert should_notify_guesses() is True

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES.append(NotificatonType.SOLVES)
    assert should_notify_guesses() is True

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = []
    assert should_notify_guesses() is False

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificatonType.SOLVES]
    assert should_notify_guesses() is False

    settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED = False
    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificatonType.GUESSES]
    assert should_notify_guesses() is False


def test_should_notify_solves(settings):
    NotificatonType = settings.ENUM_NOTIFICATION_TYPE

    settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED = True
    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificatonType.SOLVES]
    assert should_notify_solves() is True

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES.append(NotificatonType.GUESSES)
    assert should_notify_solves() is True

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = []
    assert should_notify_solves() is False

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificatonType.GUESSES]
    assert should_notify_solves() is False

    settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED = False
    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificatonType.SOLVES]
    assert should_notify_solves() is False


def test_should_notify_unlocks(settings):
    NotificatonType = settings.ENUM_NOTIFICATION_TYPE

    settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED = True
    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificatonType.UNLOCKS]
    assert should_notify_unlocks() is True

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES.append(NotificatonType.GUESSES)
    assert should_notify_unlocks() is True

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = []
    assert should_notify_unlocks() is False

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificatonType.GUESSES]
    assert should_notify_unlocks() is False

    settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED = False
    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificatonType.UNLOCKS]
    assert should_notify_unlocks() is False
