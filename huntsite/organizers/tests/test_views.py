from django.urls import reverse
import pytest

from huntsite.users.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_organizer_dashboard_view(client):
    # Anonymous user should get 404
    response = client.get(reverse("organizer_dashboard"))
    assert response.status_code == 404

    # Regular user should get 404
    user = UserFactory()
    client.force_login(user)
    response = client.get(reverse("organizer_dashboard"))
    assert response.status_code == 404

    # User with permissions should be able to access
    organizer = UserFactory(is_organizer=True)
    client.force_login(organizer)
    response = client.get(reverse("organizer_dashboard"))
    assert response.status_code == 200
