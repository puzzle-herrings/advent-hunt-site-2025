from django.apps import AppConfig


class PuzzlesConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'huntsite.puzzles'

    def ready(self):
        from huntsite.puzzles import signals

        import logfire

        logfire.install_auto_tracing(modules=["huntsite.puzzles.services"], min_duration=0.01)
