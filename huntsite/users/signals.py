from django.contrib.auth import get_user_model
from django.db.models.signals import post_save
from django.dispatch import receiver

from huntsite.users.models import TeamProfile


@receiver(post_save, sender=get_user_model())
def create_team_profile(sender, instance, created, **kwargs):
    if created:
        TeamProfile.objects.create(user=instance)
