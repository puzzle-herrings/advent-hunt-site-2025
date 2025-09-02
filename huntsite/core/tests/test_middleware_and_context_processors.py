from django.test import Client
from django.urls import reverse
from django.utils import timezone
import pytest

from huntsite.core.utils import HuntState
from huntsite.users.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_time_travel():
    """Time Travel middleware and context processor should work together"""
    # Anonymous user
    anon_client = Client()
    user = UserFactory()
    response = anon_client.get(reverse("home"))
    assert response.status_code == 200
    assert "time_traveling_at" not in response.context
    assert abs((response.context["effective_now"] - timezone.now()).total_seconds()) < 1

    # Regular user
    user_client = Client()
    user_client.force_login(user)
    response = user_client.get(reverse("home"))
    assert response.status_code == 200
    assert "time_traveling_at" not in response.context
    assert abs((response.context["effective_now"] - timezone.now()).total_seconds()) < 1

    # Tester without time travel set
    tester = UserFactory(is_tester=True)
    tester_client = Client()
    tester_client.force_login(tester)
    response = tester_client.get(reverse("home"))
    assert response.status_code == 200
    assert "time_traveling_at" in response.context
    assert response.context["time_traveling_at"] is None
    assert "time_travel_form" in response.context
    assert abs((response.context["effective_now"] - timezone.now()).total_seconds()) < 1


def test_hunt_state(client, settings):
    """Hunt State middleware and context processor should work together"""
    # Prehunt
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)
    response = client.get(reverse("home"))
    assert response.status_code == 200
    assert response.context["hunt_state"] == HuntState.PREHUNT

    # Live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    response = client.get(reverse("home"))
    assert response.status_code == 200
    assert response.context["hunt_state"] == HuntState.LIVE

    # Ended
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)
    response = client.get(reverse("home"))
    assert response.status_code == 200
    assert response.context["hunt_state"] == HuntState.ENDED
