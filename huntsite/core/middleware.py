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
            time_traveling_at = sessions.get_time_travel_at(request)
            logger.trace(
                "User {user} is time traveling at {time_traveling_at}",
                user=request.user,
                time_traveling_at=time_traveling_at,
            )
            request.time_traveling_at = time_traveling_at
        else:
            time_traveling_at = None

        if time_traveling_at:
            request.effective_now = time_traveling_at
        else:
            request.effective_now = timezone.now()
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
