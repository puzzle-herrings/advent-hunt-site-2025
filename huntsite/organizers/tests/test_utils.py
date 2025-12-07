from huntsite.organizers.utils import (
    should_notify_guesses,
    should_notify_secret_meta_guesses,
    should_notify_solves,
    should_notify_unlocks,
)


def test_should_notify_guesses(settings):
    NotificationType = settings.ENUM_NOTIFICATION_TYPE

    settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED = True
    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificationType.GUESSES]
    assert should_notify_guesses() is True

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES.append(NotificationType.SOLVES)
    assert should_notify_guesses() is True

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = []
    assert should_notify_guesses() is False

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificationType.SOLVES]
    assert should_notify_guesses() is False

    settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED = False
    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificationType.GUESSES]
    assert should_notify_guesses() is False


def test_should_notify_secret_meta_guesses(settings):
    NotificationType = settings.ENUM_NOTIFICATION_TYPE

    settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED = True
    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificationType.SECRET_META_GUESSES]
    assert should_notify_secret_meta_guesses() is True

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES.append(NotificationType.GUESSES)
    assert should_notify_secret_meta_guesses() is True

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = []
    assert should_notify_secret_meta_guesses() is False

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificationType.GUESSES]
    assert should_notify_secret_meta_guesses() is False

    settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED = False
    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificationType.SECRET_META_GUESSES]
    assert should_notify_secret_meta_guesses() is False


def test_should_notify_solves(settings):
    NotificationType = settings.ENUM_NOTIFICATION_TYPE

    settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED = True
    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificationType.SOLVES]
    assert should_notify_solves() is True

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES.append(NotificationType.GUESSES)
    assert should_notify_solves() is True

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = []
    assert should_notify_solves() is False

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificationType.GUESSES]
    assert should_notify_solves() is False

    settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED = False
    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificationType.SOLVES]
    assert should_notify_solves() is False


def test_should_notify_unlocks(settings):
    NotificationType = settings.ENUM_NOTIFICATION_TYPE

    settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED = True
    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificationType.UNLOCKS]
    assert should_notify_unlocks() is True

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES.append(NotificationType.GUESSES)
    assert should_notify_unlocks() is True

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = []
    assert should_notify_unlocks() is False

    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificationType.GUESSES]
    assert should_notify_unlocks() is False

    settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED = False
    settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES = [NotificationType.UNLOCKS]
    assert should_notify_unlocks() is False
