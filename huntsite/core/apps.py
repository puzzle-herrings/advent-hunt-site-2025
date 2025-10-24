from django.apps import AppConfig
from django.db.models.signals import post_migrate

def sync_site_from_settings(*args, **kwargs):
    """Sync Site model with settings after migrations."""
    from django.conf import settings
    from django.contrib.sites.models import Site

    site, _ = Site.objects.get_or_create(pk=settings.SITE_ID)
    site.domain = settings.SITE_DOMAIN
    site.name = settings.SITE_NAME
    site.save()

class PuzzlesConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'huntsite.core'

    def ready(self):
        post_migrate.connect(sync_site_from_settings, sender=self)
