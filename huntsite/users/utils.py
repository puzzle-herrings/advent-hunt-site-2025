from functools import wraps

from django.http import Http404


def is_organizer(user) -> bool:
    """Check if a user is an organizer."""
    return user.is_authenticated and user.is_organizer


def organizer_required(view_func):
    """Decorator to require that the user is an organizer."""

    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not is_organizer(request.user):
            raise Http404
        return view_func(request, *args, **kwargs)

    return _wrapped_view


def is_tester(user) -> bool:
    """Check if a user is a tester."""
    return user.is_authenticated and user.is_tester


def tester_required(view_func):
    """Decorator to require that the user is a tester."""

    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not is_tester(request.user):
            raise Http404
        return view_func(request, *args, **kwargs)

    return _wrapped_view


def is_supertester(user) -> bool:
    """Check if a user is a supertester."""
    return user.is_authenticated and user.is_supertester


def supertester_required(view_func):
    """Decorator to require that the user is a supertester."""

    @wraps(view_func)
    def _wrapped_view(request, *args, **kwargs):
        if not is_supertester(request.user):
            raise Http404
        return view_func(request, *args, **kwargs)

    return _wrapped_view


def was_tester(user) -> bool:
    """Check if a user is a past tester."""
    return user.is_authenticated and user.was_tester
