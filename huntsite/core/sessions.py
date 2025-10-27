from datetime import datetime

from loguru import logger

TIME_TRAVEL_SESSION_VAR = "time_traveling_at"


def get_time_travel_at(session):
    time_traveling_at = session.get(TIME_TRAVEL_SESSION_VAR)
    if time_traveling_at:
        return datetime.fromisoformat(time_traveling_at)
    return None


def set_time_travel_at(session, time_travel_to: datetime):
    if time_travel_to is None:
        if TIME_TRAVEL_SESSION_VAR in session:
            session.pop(TIME_TRAVEL_SESSION_VAR)
            logger.success("Time travel reset successful.", event="time_travel_reset")

    else:
        session[TIME_TRAVEL_SESSION_VAR] = time_travel_to.isoformat()
        logger.success(f"Time traveling to {time_travel_to.isoformat()}.", event="time_travel_set")
