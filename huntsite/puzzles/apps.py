from django.apps import AppConfig


class PuzzlesConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'huntsite.puzzles'

    def ready(self):
        from huntsite.puzzles import signals
