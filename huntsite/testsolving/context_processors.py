from huntsite.testsolving.forms import TimeTravelForm
from huntsite.testsolving.session_handlers import read_time_travel_session_var
from huntsite.users.services import is_tester


def time_travel(request):
    if is_tester(request.user):
        time_traveling_at = read_time_travel_session_var(request)
        form = TimeTravelForm({"time_travel_to": time_traveling_at})
        return {
            "time_traveling_at": time_traveling_at,
            "time_travel_form": form,
        }
    return {}
