from django.conf import settings

NotificationType = settings.ENUM_NOTIFICATION_TYPE


def should_notify_guesses() -> bool:
    return (
        settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED
        and NotificationType.GUESSES in settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES
    )


def should_notify_secret_meta_guesses() -> bool:
    return (
        settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED
        and NotificationType.SECRET_META_GUESSES in settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES
    )


def should_notify_solves() -> bool:
    return (
        settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED
        and NotificationType.SOLVES in settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES
    )


def should_notify_unlocks() -> bool:
    return (
        settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED
        and NotificationType.UNLOCKS in settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES
    )


def should_notify_new_users() -> bool:
    return (
        settings.ORGANIZERS_DISCORD_NOTIFICATIONS_ENABLED
        and NotificationType.NEW_USERS in settings.ORGANIZERS_DISCORD_NOTIFICATION_TYPES
    )
