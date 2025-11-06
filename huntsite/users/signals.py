from django.contrib.auth import get_user_model
from django.db.models.signals import post_save
from django.dispatch import receiver

from huntsite.organizers.services import post_message_to_discord_on_commit
from huntsite.organizers.utils import should_notify_new_users
from huntsite.users.models import TeamProfile


@receiver(post_save, sender=get_user_model())
def create_team_profile(sender, instance, created, **kwargs):
    if created:
        TeamProfile.objects.create(user=instance)


@receiver(post_save, sender=get_user_model())
def notify_new_user(sender, instance, created, **kwargs):
    if created and should_notify_new_users():
        message = f"👤 New team registered: {instance.team_name}"
        post_message_to_discord_on_commit(message)
