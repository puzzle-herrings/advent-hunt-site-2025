from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from huntsite.puzzles.models import UserPuzzleState


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_user_puzzle_state(sender, instance, created, **kwargs):
    if created:
        user_puzzle_state = UserPuzzleState(user=instance)
        user_puzzle_state.full_clean()
        user_puzzle_state.save()
