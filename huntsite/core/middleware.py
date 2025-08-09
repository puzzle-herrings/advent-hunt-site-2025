from django.utils import timezone
from loguru import logger

import huntsite.core.sessions as sessions
from huntsite.core.utils import get_hunt_state
from huntsite.users.utils import is_tester


class TimeTravelMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if is_tester(request.user):
            request.time_traveling_at = sessions.get_time_travel_at(request)
        else:
            request.time_traveling_at = None
        request.effective_now = request.time_traveling_at or timezone.now()
        if request.time_traveling_at:
            logger.trace(
                "User {user} is time traveling at {time_traveling_at}",
                user=request.user,
                time_traveling_at=request.time_traveling_at,
            )

        response = self.get_response(request)
        return response


class HuntStateMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if is_tester(request.user) and request.time_traveling_at:
            now = request.time_traveling_at
        else:
            now = timezone.now()

        request.hunt_state = get_hunt_state(now)

        response = self.get_response(request)
        return response
