from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone
import pytest

from huntsite.core.middleware import HuntStateMiddleware
from huntsite.core.utils import HuntState

pytestmark = pytest.mark.django_db


def test_hunt_state_middleware(settings, mocker):
    request_factory = RequestFactory()

    get_response = mocker.Mock()
    middleware = HuntStateMiddleware(get_response)

    # Prehunt
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() + timezone.timedelta(days=1)
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() + timezone.timedelta(days=2)
    request = request_factory.get(reverse("home"))
    request.user = AnonymousUser()
    response = middleware(request)
    assert request.hunt_state == HuntState.PREHUNT
    assert response == get_response.return_value

    # Live
    settings.HUNT_IS_LIVE_DATETIME = timezone.now() - timezone.timedelta(days=2)
    request = request_factory.get(reverse("home"))
    request.user = AnonymousUser()
    response = middleware(request)
    assert request.hunt_state == HuntState.LIVE
    assert response == get_response.return_value

    # Ended
    settings.HUNT_IS_ENDED_DATETIME = timezone.now() - timezone.timedelta(days=1)
    request = request_factory.get(reverse("home"))
    request.user = AnonymousUser()
    response = middleware(request)
    assert request.hunt_state == HuntState.ENDED
    assert response == get_response.return_value
