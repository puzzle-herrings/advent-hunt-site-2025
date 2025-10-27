from django.utils import timezone
from loguru import logger
import shortuuid

import huntsite.core.sessions as sessions
from huntsite.core.utils import get_hunt_state
from huntsite.users.utils import is_organizer, is_supertester, is_tester


class TimeTravelMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Only testers can time travel
        if is_tester(request.user):
            request.time_traveling_at = sessions.get_time_travel_at(request.session)
        else:
            request.time_traveling_at = None
        request.effective_now = request.time_traveling_at or timezone.now()
        response = self.get_response(request)
        return response


class HuntStateMiddleware:
    """Middleware to determine the current hunt state and attach it to the request.
    Requires being run after TimeTravelMiddleware.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Requires TimeTravelMiddleware to have already run
        now = request.effective_now
        request.hunt_state = get_hunt_state(now)
        response = self.get_response(request)
        return response


class RequestIdMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Create a unique request ID
        request_id = shortuuid.uuid()
        request.request_id = request_id
        response = self.get_response(request)
        response["X-Request-ID"] = request_id
        return response


class LogContextMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        with logger.contextualize(
            request_id=request.request_id,
            user_id=request.user.id if request.user.is_authenticated else None,
            username=request.user.username if request.user.is_authenticated else None,
            team_name=request.user.team_name if request.user.is_authenticated else None,
            user_is_tester=is_tester(request.user),
            user_is_supertester=is_supertester(request.user),
            user_is_organizer=is_organizer(request.user),
            user_is_staff=request.user.is_staff if request.user.is_authenticated else False,
            time_traveling_at=(
                request.time_traveling_at.isoformat() if request.time_traveling_at else None
            ),
            effective_now=request.effective_now.isoformat(),
            hunt_state=str(request.hunt_state),
        ):
            response = self.get_response(request)
            return response
