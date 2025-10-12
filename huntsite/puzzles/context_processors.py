from django.utils.functional import SimpleLazyObject


def _get_user_puzzle_state(user):
    if user.is_authenticated:
        return user.puzzle_state
    else:
        return None


def user_puzzle_state(request):
    return {"user_puzzle_state": SimpleLazyObject(lambda: _get_user_puzzle_state(request.user))}
