from django.conf import settings


def cf_turnstile_settings(request):
    return {"CF_TURNSTILE_ENABLE": settings.CF_TURNSTILE_ENABLE}
