from datetime import datetime

from loguru import logger

TIME_TRAVEL_SESSION_VAR = "time_traveling_at"


def get_time_travel_at(request):
    time_traveling_at = request.session.get(TIME_TRAVEL_SESSION_VAR)
    if time_traveling_at:
        return datetime.fromisoformat(time_traveling_at)
    return None


def set_time_travel_at(request, time_travel_to: datetime):
    if time_travel_to is None:
        if TIME_TRAVEL_SESSION_VAR in request.session:
            request.session.pop(TIME_TRAVEL_SESSION_VAR)
            logger.success(
                f"Time travel reset for user {request.user.username}.", event="time_travel_reset"
            )

    else:
        request.session[TIME_TRAVEL_SESSION_VAR] = time_travel_to.isoformat()
        logger.success(
            f"User {request.user.username} is time traveling to {time_travel_to.isoformat()}.",
            event="time_travel_set",
        )
