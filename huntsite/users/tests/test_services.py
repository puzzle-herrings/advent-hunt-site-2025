from textwrap import dedent
import threading

from django.core import mail
from django.core.mail.backends.locmem import EmailBackend as LocMemEmailBackend
import pytest

from huntsite.users.factories import NO_EMAIL_ADDRESSES, EmailAddressFactory, UserFactory
from huntsite.users.models import EmailRecord
from huntsite.users.services import (
    _unmark,
    email_address_select_all_active,
    send_email,
    user_deactivate,
)

pytestmark = pytest.mark.django_db


def test_user_deactivate(client):
    # User with one email address
    user1 = UserFactory()
    assert user1.is_active
    assert not user1.username.startswith("deactivated-")
    assert "(Deactivated)" not in user1.team_name
    assert not user1.email.endswith("@deactivated.adventhunt.com")
    assert user1.emailaddress_set.count() == 1
    user_deactivate(user1)
    assert not user1.is_active
    assert user1.username.startswith("deactivated-")
    assert "(Deactivated)" in user1.team_name
    assert user1.email.endswith("@deactivated.adventhunt.com")
    assert user1.emailaddress_set.count() == 0

    # User with multiple email addresses
    user2 = UserFactory(email_addresses=["dancer@example.com", "prancer@example.com"])
    assert user2.is_active
    assert user2.emailaddress_set.count() == 3
    user_deactivate(user2)
    assert not user2.is_active
    assert user2.emailaddress_set.count() == 0

    # User with no email addresses
    user3 = UserFactory(email_addresses=NO_EMAIL_ADDRESSES)
    assert user3.emailaddress_set.count() == 0
    assert user3.is_active
    user_deactivate(user3)
    assert not user3.is_active


def test_active_email_select():
    user1_email = EmailAddressFactory(user=UserFactory())
    user2 = UserFactory()
    user2_email1 = EmailAddressFactory(user=user2)
    user2_email2 = EmailAddressFactory(user=user2)
    admin_email = EmailAddressFactory(user=UserFactory(is_staff=True))
    deactivated_email = EmailAddressFactory(user=UserFactory(is_active=False))
    tester_email = EmailAddressFactory(user=UserFactory(is_tester=True))

    emails = email_address_select_all_active()
    assert user1_email in emails
    assert user2_email1 in emails
    assert user2_email2 in emails
    assert admin_email in emails
    assert tester_email in emails
    assert deactivated_email not in emails


def test_markdown_unmark():
    message = "foo [bar](https://www.adventhunt.com) baz"
    expected = "foo bar (https://www.adventhunt.com) baz"
    assert _unmark(message) == expected

    message = dedent("""\
    Here's a first **paragraph**. There's a [link](https://www.adventhunt.com) in it.

    And here's a _second_ paragraph.
    """)
    expected = dedent("""\
    Here's a first paragraph. There's a link (https://www.adventhunt.com) in it.

    And here's a second paragraph.
    """).strip()
    output = _unmark(message)
    assert output == expected, output


@pytest.mark.django_db(transaction=True)
def test_send_email(settings):
    subject = "Test Subject"
    message = "Test Message"

    n_emails = int(settings.EMAIL_BATCH_SIZE * 1.5)

    email_addresses = [EmailAddressFactory() for _ in range(n_emails)]

    assert mail.outbox == []
    assert EmailRecord.objects.count() == 0

    recipients = [email.email for email in email_addresses]
    thread = send_email(subject, message, recipients)
    thread.join(timeout=2)
    assert not thread.is_alive(), "worker thread did not finish"

    assert len(mail.outbox) == 2
    assert mail.outbox[0].subject == subject
    assert mail.outbox[0].body == message
    assert mail.outbox[0].to == [settings.EMAIL_REPLY_TO]
    assert mail.outbox[0].bcc == recipients[: settings.EMAIL_BATCH_SIZE]

    assert mail.outbox[1].subject == subject
    assert mail.outbox[1].body == message
    assert mail.outbox[0].to == [settings.EMAIL_REPLY_TO]
    assert mail.outbox[1].bcc == recipients[settings.EMAIL_BATCH_SIZE :]

    email_record = EmailRecord.objects.first()
    assert email_record.subject == subject
    assert email_record.message == message
    assert set(email_record.recipients) == set(recipients)
    assert set(email_record.succeeded) == set(recipients)
    assert email_record.recipients_count == len(recipients)
    assert email_record.succeeded_count == len(recipients)
    assert email_record.finished_at is not None


class FailingEmailBackend(LocMemEmailBackend):
    send_messages_counter = 0  # class variable
    lock = threading.Lock()

    @classmethod
    def increment_counter(cls):
        with cls.lock:
            cls.send_messages_counter += 1

    def send_messages(self, email_messages):
        self.increment_counter()
        if self.send_messages_counter >= 3:
            raise Exception("Simulated email sending failure")
        super().send_messages(email_messages)


@pytest.mark.django_db(transaction=True)
def test_send_email_error(settings):
    # Expect 2 successful batches, then failures
    settings.EMAIL_BACKEND = "huntsite.users.tests.test_services.FailingEmailBackend"

    subject = "Test Subject"
    message = "Test Message"

    n_emails = int(settings.EMAIL_BATCH_SIZE * 5)

    email_addresses = [EmailAddressFactory() for _ in range(n_emails)]

    assert mail.outbox == []
    assert EmailRecord.objects.count() == 0

    recipients = [email.email for email in email_addresses]
    thread = send_email(subject, message, recipients)
    thread.join(timeout=2)
    assert not thread.is_alive(), "worker thread did not finish"

    assert FailingEmailBackend.send_messages_counter == 3  # should break loop on 3rd batch
    assert len(mail.outbox) == 2  # only 2 batches should have succeeded
    email_record = EmailRecord.objects.first()
    assert email_record.subject == subject
    assert email_record.message == message
    assert set(email_record.recipients) == set(recipients)
    assert email_record.succeeded_count == settings.EMAIL_BATCH_SIZE * 2
    assert email_record.finished_at
