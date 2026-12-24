from django.urls import reverse
import pytest

from huntsite.users.factories import UserFactory

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("query", ["rudolph", "red.nose@example.com", "Reindeer Games"])
def test_team_profile_search(client, query):
    """Team profiles can be searched by username, email, and team name."""
    client.force_login(
        UserFactory(
            username="admin",
            email="admin@example.com",
            team_name="Admins",
            is_staff=True,
            is_superuser=True,
        )
    )
    user = UserFactory(
        username="rudolph", email="red.nose@example.com", team_name="Reindeer Games"
    )

    response = client.get(reverse("admin:users_teamprofile_changelist"), {"q": query})

    assert response.status_code == 200
    assert list(response.context["cl"].result_list) == [user.profile]
