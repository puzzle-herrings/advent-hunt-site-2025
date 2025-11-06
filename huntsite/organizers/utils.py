from django.conf import settings

NotificatonType = settings.ENUM_NOTIFICATION_TYPE


def should_notify_guesses() -> bool:
    return (
        settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED
        and NotificatonType.GUESSES in settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES
    )


def should_notify_solves() -> bool:
    return (
        settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED
        and NotificatonType.SOLVES in settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES
    )


def should_notify_unlocks() -> bool:
    return (
        settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED
        and NotificatonType.UNLOCKS in settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES
    )
