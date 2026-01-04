from django.urls import reverse
from django.utils import timezone
import pytest

pytestmark = pytest.mark.django_db


def test_clientside_controls_view_requires_hunt_end(client, settings):
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=1)

    response = client.get(reverse("clientside_controls"))
    assert response.status_code == 404

    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)

    response = client.get(reverse("clientside_controls"))
    assert response.status_code == 200
    assert "Answer Checker Controls" in response.content.decode()
