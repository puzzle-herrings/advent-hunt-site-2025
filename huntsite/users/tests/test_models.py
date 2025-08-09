import pytest

from huntsite.users.factories import UserFactory
from huntsite.users.models import User

pytestmark = pytest.mark.django_db


def test_participants_user_manager():
    assert User.objects.count() == 0
    assert User.participants.count() == 0

    normal_user = UserFactory(username="normie")
    UserFactory(username="admin", is_staff=True, is_superuser=True)
    UserFactory(username="tester", is_tester=True)
    UserFactory(username="organizer", is_organizer=True)

    assert User.objects.count() == 4
    assert User.participants.count() == 1
    assert User.participants.first() == normal_user
