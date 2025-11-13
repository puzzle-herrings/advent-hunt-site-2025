from io import StringIO
from itertools import islice
import threading
from time import sleep
from typing import Collection, Iterable, Iterator

from allauth.account.models import EmailAddress
import anymail.exceptions
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import close_old_connections, transaction
from django.template.loader import render_to_string
from django.utils import timezone
from loguru import logger
import markdown
from markdown import Markdown

from huntsite.users.models import EmailRecord, User


@transaction.atomic
def user_deactivate(user: User):
    logger.debug(f"Deactivating user '{user.username}'...", event="user_deactivate_start")
    user.is_active = False
    old_username = user.username
    user.username = f"deactivated-{old_username}"
    user.team_name = f"{user.team_name} (Deactivated)"
    user.email = (
        user.email.replace("@", "__at__").replace(".", "__dot__") + "@deactivated.adventhunt.com"
    )
    user.set_unusable_password()
    user.save()
    # Remove allauth email addresses
    email_addresses = EmailAddress.objects.filter(user=user)
    email_addresses.delete()
    logger.success(
        f"Deactivated user {old_username}, new username is {user.username}",
        old_username=old_username,
        new_username=user.username,
        event="user_deactivate",
    )


def user_clear_password(user: User):
    """Clears a user password. This makes them unable to log in until they perform a password
    reset."""
    user.set_password("")
    user.save()
    logger.success(f"Cleared password for user '{user.username}'", event="user_clear_password")


def email_address_select_all_active():
    """Select all email addresses for active users."""
    return EmailAddress.objects.exclude(user__is_active=False).order_by("user").all()


# https://stackoverflow.com/a/54923798
def _unmark_element(element, stream=None):
    """Recursive function to convert markdown to plain text."""
    if stream is None:
        stream = StringIO()
    if element.text:
        stream.write(element.text)
    for sub in element:
        _unmark_element(sub, stream)
    if element.tag == "p":
        # Linebreaks after paragraphs
        stream.write("\n")
    if element.tag == "a":
        # Add the URL after the link text
        stream.write(f" ({element.get('href')})")
    if element.tail:
        stream.write(element.tail)
    return stream.getvalue()


# patching Markdown
markdown.Markdown.output_formats["plain"] = _unmark_element
__md = Markdown(output_format="plain")
__md.stripTopLevelTags = False


def _unmark(text: str) -> str:
    return __md.convert(text)


def send_email(subject: str, message: str, recipient_list: Collection[str]) -> threading.Thread:
    """Send email to a list of recipients as BCC, with a markdown message converted to both HTML
    and plaintext."""

    email_record = EmailRecord(subject=subject, message=message, recipients=list(recipient_list))
    email_record.full_clean()
    email_record.save()

    logger.info(
        f"Queuing email with subject '{subject}' to {len(recipient_list)} recipients.",
        email_record_id=email_record.id,
        event="email_queued",
    )

    message_html = render_to_string("email.html", {"content": markdown.markdown(message)})
    message_plain = _unmark(message)

    kwargs = {
        "subject": subject,
        "message_plain": message_plain,
        "message_html": message_html,
        "recipient_list": recipient_list,
        "email_record_id": email_record.id,
    }
    thread = threading.Thread(target=_send_email_worker, kwargs=kwargs, name="send_email_worker")
    thread.start()
    return thread


def _batched(iterable: Iterable, n: int) -> Iterator[tuple]:
    "Batch data into lists of length n. The last batch may be shorter."
    # batched('ABCDEFG', 3) --> ABC DEF G
    it = iter(iterable)
    while True:
        batch = tuple(islice(it, n))
        if not batch:
            return
        yield batch


def _send_email_worker(
    subject: str,
    message_plain: str,
    message_html: str,
    recipient_list: Collection[str],
    email_record_id,
):
    """Worker function to send emails in batches in a background thread."""

    close_old_connections()
    for batch in _batched(recipient_list, settings.EMAIL_BATCH_SIZE):
        email = EmailMultiAlternatives(
            subject=subject,
            body=message_plain,
            to=(settings.EMAIL_REPLY_TO,),
            reply_to=(settings.EMAIL_REPLY_TO,),
            bcc=batch,
        )
        email.attach_alternative(message_html, "text/html")

        # Send email
        with logger.contextualize(email_record_id=email_record_id, email_subject=subject):
            try:
                email.send()
                with transaction.atomic():
                    email_record = EmailRecord.objects.get(id=email_record_id)
                    email_record.succeeded.extend(batch)
                    email_record.full_clean()
                    email_record.save(update_fields=("succeeded",))
            except anymail.exceptions.AnymailAPIError as e:
                if e.status_code == 429:
                    # 429 Too Many Requests - rate limit exceeded
                    logger.warning(
                        f"Email provider service rate limit exceeded: {e}",
                        exception=e,
                        event="email_send_rate_limited",
                    )
                    # Wait and retry once if we have a Retry-After header
                    if retry_after := e.response.headers.get("Retry-After"):
                        try:
                            sleep(float(retry_after))
                            email.send()
                            with transaction.atomic():
                                email_record = EmailRecord.objects.get(id=email_record_id)
                                email_record.succeeded.extend(batch)
                                email_record.full_clean()
                                email_record.save(update_fields=("succeeded",))
                        except ValueError as e:
                            if "could not convert string to float" in str(e):
                                logger.exception(
                                    f"Retry-After header value was not a number: '{retry_after}'. "
                                    "Did not try again.",
                                    event="email_send_error",
                                )
                            else:
                                logger.exception(
                                    f"Error sending email batch again after rate limit wait: {e}",
                                    exception=e,
                                    event="email_send_error",
                                )
                        except Exception as e:
                            logger.exception(
                                f"Error sending email batch again after rate limit wait: {e}",
                                exception=e,
                                event="email_send_error",
                            )
                            break
                else:
                    logger.exception(
                        f"Anymail API error: {e}",
                        status_code=e.status_code,
                        exception=e,
                        event="email_send_error",
                    )
                    break
            except anymail.exceptions.AnymailError as e:
                logger.exception(
                    f"Error sending email batch: {e}",
                    exception=e,
                    event="email_send_error",
                )
                break
            except Exception as e:
                logger.exception(
                    f"Unexpected error sending email batch: {e}",
                    exception=e,
                    event="email_send_error",
                )
                break

        sleep(settings.EMAIL_RATE_LIMIT_DELAY)

    with transaction.atomic():
        email_record = EmailRecord.objects.get(id=email_record_id)
        email_record.finished_at = timezone.now()
        email_record.full_clean()
        email_record.save(update_fields=("finished_at",))
    close_old_connections()

    logger.success(
        f"Finished sending email with subject '{subject}' to {email_record.succeeded_count} "
        f"out of {email_record.recipients_count} recipients.",
        email_record_id=email_record_id,
        event="email_send_complete",
    )
