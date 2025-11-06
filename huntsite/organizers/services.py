import atexit
from concurrent.futures import ThreadPoolExecutor

from discord_webhook import DiscordWebhook
from django.conf import settings

_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="discord_webhook")


def post_message_to_discord(message: str):
    future = _executor.submit(_post_message_worker, message)
    return future


def _post_message_worker(message: str):
    message = DiscordWebhook(
        url=settings.ORGANIZERS_DISCORD_WEBHOOK_URL,
        content=message,
        rate_limit_retry=True,
        timeout=5,
    )
    return message.execute()


@atexit.register
def _shutdown_executor():
    _executor.shutdown(wait=True)
