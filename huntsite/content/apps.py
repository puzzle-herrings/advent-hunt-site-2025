from django.apps import AppConfig


class ContentConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'huntsite.content'

    def ready(self):
        from huntsite.content import signals
