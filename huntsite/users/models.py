import re
import unicodedata

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.contrib.auth.models import UserManager as DefaultUserManager
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Prefetch


class UserQuerySet(models.QuerySet):
    """Custom QuerySet for the Puzzle model with some useful methods."""

    def with_profile(self):
        return self.select_related("profile")

    def with_flairs(self):
        return self.prefetch_related(Prefetch("flairs", queryset=Flair.objects.all()))

    def with_puzzle_state(self):
        return self.select_related("puzzle_state")

    def filter_participants_or_user(self, user):
        """Filter to only active nonprivileged users and self."""
        is_participant = (
            models.Q(is_active=True)
            & models.Q(is_tester=False)  # Supertesters are also automatically testers
            & models.Q(was_tester=False)
            & models.Q(is_organizer=False)
            # Staff/Superusers are also automatically other roles
        )
        if user.is_authenticated:
            return self.filter(is_participant | models.Q(id=user.id))
        else:
            return self.filter(is_participant)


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

BANNED_CODEPOINTS = (
    0x200B,  # ZERO WIDTH SPACE
    0x00AD,  # SOFT HYPHEN
    0xFEFF,  # Byte Order Mark / ZERO WIDTH NO-BREAK SPACE
    0x2060,  # WORD JOINER
)

CONTROL_CODE_RANGES = (
    (0x0000, 0x001F),  # C0 Controls
    (0x007F, 0x009F),  # C1 Controls
)


def is_banned_character(char):
    codepoint = ord(char)
    if codepoint in BANNED_CODEPOINTS:
        return True
    if any(start <= codepoint <= end for start, end in CONTROL_CODE_RANGES):
        return True
    return False


SPACE_CODEPOINTS = (
    0x00A0,  # NO-BREAK SPACE
    (0x2000, 0x200A),  # EN QUAD to HAIR SPACE
    0x202F,  # NARROW NO-BREAK SPACE
    0x205F,  # MEDIUM MATHEMATICAL SPACE
    0x3000,  # IDEOGRAPHIC SPACE
)

SPACE_REGEX = re.compile(
    r"["
    + r"".join(
        rf"\u{cp:04X}" if isinstance(cp, int) else rf"\u{cp[0]:04X}-\u{cp[1]:04X}"
        for cp in SPACE_CODEPOINTS
    )
    + r"]"
)


def normalize_team_name(value: str) -> tuple[str, str]:
    """Normalize the team name and create a compare key for uniqueness checks."""
    # Normalize team name
    value = unicodedata.normalize("NFC", value)
    value = SPACE_REGEX.sub(" ", value)  # Replace all space-like characters with spaces
    value = value.strip()  # Trim leading/trailing whitespace

    # Create a compare key for uniqueness checks
    compare_key = value.casefold()
    compare_key = " ".join(compare_key.split())  # Collapse all whitespace to single spaces
    return value, compare_key


def validate_team_name(value: str) -> str:
    value = unicodedata.normalize("NFC", value)
    banned_chars = [f"U+{ord(c):04X}" for c in value if is_banned_character(c)]
    if banned_chars:
        raise ValidationError(
            f"Team name contains disallowed characters: {', '.join(banned_chars)}"
        )
    return value


class User(AbstractUser):
    team_name = models.CharField(
        max_length=TEAM_NAME_MAX_LENGTH,
        unique=True,
        blank=False,
        help_text="How the team will be publicly displayed.",
        validators=[validate_team_name],
    )
    team_name_compare = models.CharField(
        max_length=TEAM_NAME_MAX_LENGTH,
        unique=True,
        blank=False,
        editable=False,
        help_text="A normalized version of the team name for uniqueness checks.",
    )
    is_tester = models.BooleanField(default=False, db_index=True)
    is_supertester = models.BooleanField(default=False, db_index=True)
    is_organizer = models.BooleanField(default=False, db_index=True)
    was_tester = models.BooleanField(default=False, db_index=True)

    REQUIRED_FIELDS = ["team_name"]

    objects = UserManager()
    participants = ParticipantManager.from_queryset(UserQuerySet)()

    def save(self, *args, **kwargs):
        self.team_name, self.team_name_compare = normalize_team_name(self.team_name)
        if self.is_staff:
            self.is_tester = True
            self.is_supertester = True
            self.is_organizer = True
        if self.is_supertester:
            self.is_tester = True
        super().save(*args, **kwargs)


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

    class Meta:
        ordering = ("order_by",)


class EmailRecord(models.Model):
    subject = models.CharField(max_length=255, blank=False, editable=False)
    message = models.TextField(blank=False, editable=False)
    recipients = models.JSONField(null=False, blank=False, editable=False)
    recipients_count = models.IntegerField(null=False, blank=False, editable=False)

    succeeded = models.JSONField(
        null=False,
        blank=True,
        default=list,
        editable=False,
        help_text="List of email addresses that were sent to successfully.",
    )
    succeeded_count = models.IntegerField(
        null=False,
        blank=False,
        default=0,
        editable=False,
        help_text="Number of email addresses that were sent to successfully.",
    )

    finished_at = models.DateTimeField(null=True, blank=True, editable=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields", None)
        if update_fields is not None:
            update_fields = set(update_fields)
            if "recipients" in update_fields:
                self.recipients_count = len(self.recipients)
                update_fields.add("recipients_count")
            if "succeeded" in update_fields:
                self.succeeded_count = len(self.succeeded)
                update_fields.add("succeeded_count")
            kwargs["update_fields"] = update_fields
        else:
            self.recipients_count = len(self.recipients)
            self.succeeded_count = len(self.succeeded)

        super().save(*args, **kwargs)


class PastTesterManager(UserManager):
    def get_queryset(self):
        return super().get_queryset().filter(was_tester=True)


class PastTester(User):
    class Meta:
        proxy = True

    objects = PastTesterManager()
