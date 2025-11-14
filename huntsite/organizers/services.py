import atexit
from concurrent.futures import ThreadPoolExecutor
from functools import partial

from discord_webhook import DiscordWebhook
from django.conf import settings
from django.db import transaction
from loguru import logger

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="discord_webhook")


def post_message_to_discord(message: str):
    """Posts a message to the organizers' Discord webhook asynchronously in a thread worker."""
    future = _executor.submit(_post_message_worker, message)
    return future


def post_message_to_discord_on_commit(message: str):
    """Posts a message to the organizers' Discord webhook after the current transaction commits."""
    transaction.on_commit(partial(post_message_to_discord, message))


def _post_message_worker(message: str):
    try:
        webhook = DiscordWebhook(
            url=settings.ORGANIZERS_DISCORD_WEBHOOK_URL,
            content=message,
            rate_limit_retry=True,
            timeout=5,
        )
        return webhook.execute()
    except Exception as e:
        logger.exception(
            f"Failed to post message to Discord webhook: {e}", event="discord_webhook_error"
        )


@atexit.register
def _shutdown_executor():
    _executor.shutdown(wait=True)
