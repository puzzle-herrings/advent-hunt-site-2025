from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DefaultUserManager
from django.db import models
from django.db.models import Prefetch


class UserQuerySet(models.QuerySet):
    """Custom QuerySet for the Puzzle model with some useful methods."""

    def with_profile(self):
        return self.select_related("profile")

    def with_flairs(self):
        return self.prefetch_related(
            Prefetch("flairs", queryset=Flair.objects.order_by("order_by"))
        )

    def with_puzzle_state(self):
        return self.select_related("puzzle_state")


class UserManager(DefaultUserManager.from_queryset(UserQuerySet)):
    pass


class ParticipantManager(models.Manager):
    """Custom Manager for the User model that only returns active nonprivileged users."""

    def get_queryset(self) -> models.QuerySet:
        return (
            super()
            .get_queryset()
            .filter(is_active=True)
            .filter(is_tester=False)
            .filter(is_organizer=False)
            .filter(is_staff=False)
            .filter(is_superuser=False)
        )


TEAM_NAME_MAX_LENGTH = 127


class User(AbstractUser):
    team_name = models.CharField(
        max_length=TEAM_NAME_MAX_LENGTH,
        unique=True,
        blank=False,
        help_text="How the team will be publicly displayed.",
    )
    is_tester = models.BooleanField(default=False)
    is_organizer = models.BooleanField(default=False)

    REQUIRED_FIELDS = ["team_name"]

    objects = UserManager()
    participants = ParticipantManager.from_queryset(UserQuerySet)()

    def save(self, *args, **kwargs):
        if self.is_staff:
            self.is_tester = True
            self.is_organizer = True
        super().save(*args, **kwargs)


def is_organizer(user):
    """Check if a user is an organizer."""
    return user.is_authenticated and user.is_organizer


def is_tester(user):
    """Check if a user is a tester."""
    return user.is_authenticated and user.is_tester


class TeamProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="profile"
    )
    members = models.CharField(
        max_length=255,
        blank=True,
        help_text="Who is on your team? Will be publicly shown on your team profile.",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class Flair(models.Model):
    icon = models.CharField(max_length=1023, blank=False)
    label = models.CharField(max_length=255, blank=False)
    order_by = models.IntegerField(default=0)
    users = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="flairs", blank=True)
