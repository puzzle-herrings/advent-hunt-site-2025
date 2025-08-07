from django import template

from huntsite.users.services import is_organizer, is_tester

register = template.Library()


@register.filter(name="is_tester")
def is_tester_filter(user):
    """Check if the user is a tester. Usage: `{{ user|is_tester }}`."""
    return is_tester(user)


@register.filter(name="is_organizer")
def is_organizer_filter(user):
    """Check if the user is an organizer. Usage: `{{ user|is_organizer }}`."""
    return is_organizer(user)
