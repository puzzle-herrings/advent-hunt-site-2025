from dataclasses import dataclass
import datetime
import enum

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import BooleanField, Case, Q, Value, When
from django.urls import reverse
from django.utils import timezone
from django.utils.safestring import mark_safe
import markdown

from huntsite.core.enums import HuntState
from huntsite.core.utils import get_hunt_state
from huntsite.puzzles.utils import clean_answer, normalize_answer


class PuzzleQuerySet(models.QuerySet):
    """Custom QuerySet for the Puzzle model with some useful methods."""

    def _get_visibility_for(self, user, as_of: datetime.datetime | None = None):
        as_of = as_of or timezone.now()
        hunt_state = get_hunt_state(as_of)
        has_secret_meta_unlocked = (
            user.is_authenticated and user.puzzle_state.has_secret_meta_unlocked
        )
        has_supermeta_unlocked = user.is_authenticated and user.puzzle_state.has_supermeta_unlocked

        # Filter feeders by available_at
        q = Q(puzzle_type=PuzzleType.FEEDER, available_at__lte=as_of)
        if hunt_state >= HuntState.LIVE:
            q |= Q(puzzle_type=PuzzleType.META)
        if has_secret_meta_unlocked:
            q |= Q(puzzle_type=PuzzleType.SECRET_META)
        if has_supermeta_unlocked:
            q |= Q(puzzle_type=PuzzleType.SUPERMETA)
        else:
            q |= Q(
                puzzle_type=PuzzleType.SUPERMETA,
                auto_unlock_at__lte=as_of,
            )

        return q

    def filter_visible_for(self, user, as_of: datetime.datetime | None = None):
        return self.filter(self._get_visibility_for(user, as_of=as_of))

    def with_visibility_for(self, user, as_of: datetime.datetime | None = None):
        return self.annotate(
            is_visible=Case(
                When(self._get_visibility_for(user, as_of=as_of), then=Value(True)),
                default=Value(False),
                output_field=BooleanField(),
            )
        )

    def with_canned_hints(self, as_of: datetime.datetime | None = None):
        as_of = as_of or timezone.now()
        return self.prefetch_related(
            models.Prefetch(
                "canned_hints",
                queryset=CannedHint.objects.filter(puzzle__canned_hints_available_at__lte=as_of),
            )
        )

    def with_clipboard_data(self):
        return self.select_related("clipboard_data")

    def with_external_links(self):
        return self.prefetch_related(
            models.Prefetch("external_links", queryset=ExternalLink.objects.all())
        )

    def with_errata(self):
        return self.prefetch_related(
            models.Prefetch("errata", queryset=Erratum.objects.order_by("-published_at"))
        )

    def with_intermediate_answers(self):
        return self.prefetch_related(
            models.Prefetch("intermediate_answers", queryset=IntermediateAnswer.objects.all())
        )

    def with_user_solves(self, user):
        if user.is_anonymous:
            return self.annotate(
                is_solved=models.Value(False, output_field=models.BooleanField()),
                is_secret_solved=models.Value(False, output_field=models.BooleanField()),
            )
        return self.annotate(
            is_solved=models.Exists(
                Solve.objects.filter(
                    user=user,
                    puzzle=models.OuterRef("pk"),
                    is_secret=False,
                )
            ),
            is_secret_solved=models.Exists(
                Solve.objects.filter(
                    user=user,
                    puzzle=models.OuterRef("pk"),
                    is_secret=True,
                )
            ),
        )

    def with_attributions_entry(self):
        return self.select_related("attributions_entry")


class PuzzleType(models.TextChoices):
    FEEDER = "feeder", "Feeder"
    META = "meta", "Meta"
    SECRET_META = "secret_meta", "Secret Meta"
    SUPERMETA = "supermeta", "Supermeta"


STANDARD_PUZZLE_TYPES = (PuzzleType.FEEDER, PuzzleType.META, PuzzleType.SUPERMETA)


class Puzzle(models.Model):
    # General fields
    _BASE_FIELDS = (
        "title",
        "slug",
        "puzzle_type",
        "answer",
        "answer_normalized",
        "secret_answer",
        "secret_answer_normalized",
        "pdf_url",
        "guess_limit_count",
        "guess_limit_hours",
        "canned_hints_available_at",
        "solution_pdf_url",
        "secret_solution_pdf_url",
        "order_by",
        "created_at",
        "updated_at",
    )

    title = models.CharField(max_length=255)
    slug = models.SlugField(unique=True)

    answer = models.CharField(max_length=255)
    answer_normalized = models.CharField(max_length=255, editable=False)

    secret_answer = models.CharField(max_length=255, blank=True)
    secret_answer_normalized = models.CharField(max_length=255, editable=False, blank=True)

    pdf_url = models.URLField()
    solution_pdf_url = models.URLField(blank=True)
    secret_solution_pdf_url = models.URLField(blank=True)

    canned_hints_available_at = models.DateTimeField(null=True, blank=True)

    puzzle_type = models.CharField(max_length=32, choices=PuzzleType.choices, editable=False)

    guess_limit_count = models.PositiveSmallIntegerField(default=20)
    guess_limit_hours = models.PositiveSmallIntegerField(default=24)

    # Automatically generated fields
    order_by = models.PositiveSmallIntegerField(editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Feeder-specific fields
    _FEEDER_REQUIRED_FIELDS = ("calendar_day", "available_at")
    calendar_day = models.PositiveSmallIntegerField(
        blank=True,
        null=True,
        help_text="Day of the advent calendar for this puzzle.",
        editable=False,
        validators=[MinValueValidator(1), MaxValueValidator(24)],
    )
    available_at = models.DateTimeField(blank=True, null=True)

    # Meta, Secret Meta, Supermeta fields
    _META_REQUIRED_FIELDS = ("meta_index", "icon", "pre_story_content", "post_story_content")
    _SECRET_META_REQUIRED_FIELDS = ("icon", "pre_story_content", "post_story_content")
    _SUPERMETA_REQUIRED_FIELDS = ("icon", "pre_story_content", "auto_unlock_at")
    meta_index = models.PositiveSmallIntegerField(
        blank=True,
        null=True,
        editable=False,
        validators=[MinValueValidator(1), MaxValueValidator(4)],
    )
    icon = models.CharField(max_length=255, blank=True)
    pre_story_content = models.TextField(blank=True)
    post_story_content = models.TextField(blank=True)
    auto_unlock_at = models.DateTimeField(blank=True, null=True)

    # Model Managers
    objects = PuzzleQuerySet.as_manager()

    class Meta:
        default_manager_name = "objects"
        ordering = ("order_by",)

    def __str__(self):
        return self.title

    @property
    def is_feeder(self):
        return self.puzzle_type == PuzzleType.FEEDER

    @property
    def is_meta(self):
        return self.puzzle_type == PuzzleType.META

    @property
    def is_secret_meta(self):
        return self.puzzle_type == PuzzleType.SECRET_META

    @property
    def is_supermeta(self):
        return self.puzzle_type == PuzzleType.SUPERMETA

    @property
    def natural_key(self) -> tuple:
        if self.puzzle_type == PuzzleType.FEEDER:
            return (self.puzzle_type, self.calendar_day)
        elif self.puzzle_type == PuzzleType.META:
            return (self.puzzle_type, self.meta_index)
        elif self.puzzle_type == PuzzleType.SECRET_META:
            return (self.puzzle_type,)
        elif self.puzzle_type == PuzzleType.SUPERMETA:
            return (self.puzzle_type,)

    @property
    def natural_key_slug(self):
        return "-".join(str(part) for part in self.natural_key).replace("_", "-")

    @property
    @mark_safe
    def symbol(self) -> str:
        if self.puzzle_type == PuzzleType.FEEDER:
            return str(self.calendar_day)
        else:
            return self.icon

    @property
    @mark_safe
    def symbol_spoilerfree(self):
        if self.puzzle_type == PuzzleType.FEEDER:
            return str(self.calendar_day)
        elif self.puzzle_type == PuzzleType.META:
            return "M"
        elif self.puzzle_type == PuzzleType.SECRET_META:
            raise Exception("Secret meta has no spoiler-free symbol")
        elif self.puzzle_type == PuzzleType.SUPERMETA:
            return "✪"
        else:
            raise ValueError(f"Unknown puzzle type: {self.puzzle_type}")

    @property
    def symbol_text(self):
        if self.puzzle_type == PuzzleType.FEEDER:
            return str(self.calendar_day)
        else:
            # Get initials of title
            return "".join(word[0] for word in self.title.split() if word)

    @property
    def is_hints_available(self):
        return self.canned_hints_available_at and self.canned_hints_available_at <= timezone.now()

    def get_absolute_url(self):
        """Returns the URL for the detail page of the puzzle."""
        return reverse("puzzle_detail", kwargs={"slug": self.slug})

    def get_solution_absolute_url(self):
        """Returns the URL for the detail page of the puzzle."""
        return reverse("puzzle_solution", kwargs={"slug": self.slug})

    def clean(self):
        # Check required fields
        for puzzle_type, required_fields in [
            (PuzzleType.FEEDER, self._FEEDER_REQUIRED_FIELDS),
            (PuzzleType.META, self._META_REQUIRED_FIELDS),
            (PuzzleType.SECRET_META, self._SECRET_META_REQUIRED_FIELDS),
            (PuzzleType.SUPERMETA, self._SUPERMETA_REQUIRED_FIELDS),
        ]:
            if self.puzzle_type == puzzle_type:
                for field in required_fields:
                    if not getattr(self, field):
                        raise ValidationError(f"{field} is required for {puzzle_type} puzzles.")
        # Clean answer
        self.answer = clean_answer(self.answer)
        # Clean secret answer
        if self.secret_answer:
            self.secret_answer = clean_answer(self.secret_answer)

    def save(self, *args, **kwargs):
        # Set sort key
        if self.puzzle_type == PuzzleType.FEEDER:
            self.order_by = self.calendar_day
        elif self.puzzle_type == PuzzleType.META:
            self.order_by = 100 + self.meta_index
        elif self.puzzle_type == PuzzleType.SECRET_META:
            self.order_by = 200
        elif self.puzzle_type == PuzzleType.SUPERMETA:
            self.order_by = 300
        # Normalize answer
        self.answer_normalized = normalize_answer(self.answer)
        # Normalize secret answer
        if self.secret_answer:
            self.secret_answer_normalized = normalize_answer(self.secret_answer)
        super().save(*args, **kwargs)

    @mark_safe
    def render_pre_story_content(self):
        if self.is_feeder:
            raise TypeError("Feeder puzzles do not have story content.")
        return markdown.markdown(self.pre_story_content)

    @mark_safe
    def render_post_story_content(self):
        if self.is_feeder:
            raise TypeError("Feeder puzzles do not have story content.")
        if self.is_supermeta:
            raise TypeError("Supermeta puzzles do not have post story content.")
        return markdown.markdown(self.post_story_content)


class IntermediateAnswer(models.Model):
    puzzle = models.ForeignKey(
        Puzzle, on_delete=models.CASCADE, related_name="intermediate_answers"
    )
    answer = models.CharField(max_length=255)
    answer_normalized = models.CharField(max_length=255, editable=False)
    label = models.CharField(max_length=255, blank=True, help_text="Label shown in guesses table.")
    message = models.TextField(blank=True, help_text="Message shown when this answer is guessed.")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def clean(self):
        # Clean the answer
        self.answer = clean_answer(self.answer)

    def save(self, *args, **kwargs):
        self.answer_normalized = normalize_answer(self.answer)
        super().save(*args, **kwargs)

    def label_or_default(self):
        if self.label:
            return self.label
        else:
            return GuessEvaluation.INTERMEDIATE.default_label

    def message_or_default(self):
        if self.message:
            return self.message
        else:
            from huntsite.puzzles.services import GUESS_RESPONSE_DEFAULT_MESSAGES

            return GUESS_RESPONSE_DEFAULT_MESSAGES[GuessEvaluation.INTERMEDIATE]


class CannedHint(models.Model):
    puzzle = models.ForeignKey(Puzzle, on_delete=models.CASCADE, related_name="canned_hints")
    keywords = models.CharField(max_length=255, blank=False)
    text = models.TextField()
    order_by = models.IntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("order_by",)

    @mark_safe
    def render_keywords(self):
        return markdown.markdown(self.keywords).removeprefix("<p>").removesuffix("</p>")

    @mark_safe
    def render_text(self):
        return markdown.markdown(self.text).removeprefix("<p>").removesuffix("</p>")


class ClipboardData(models.Model):
    """Model for clipboard data related to a puzzle that users can copy when viewing a puzzle
    detail page."""

    puzzle = models.OneToOneField(
        Puzzle, on_delete=models.CASCADE, related_name="clipboard_data", primary_key=True
    )
    text = models.TextField()

    class Meta:
        verbose_name_plural = "Clipboard Data"


class ExternalLink(models.Model):
    """Model for external links related to a puzzle that will be displayed on the puzzle detail
    page."""

    puzzle = models.ForeignKey(Puzzle, on_delete=models.CASCADE, related_name="external_links")
    html = models.CharField(
        default='<i class="bi bi-box-arrow-up-right"></i>',
        max_length=255,
        help_text="HTML displayed for the link (child of <a> tag).",
    )
    description = models.CharField(max_length=255)
    url = models.URLField()
    order_by = models.IntegerField(default=0)

    class Meta:
        verbose_name_plural = "External Links"
        ordering = ("order_by",)

    def __str__(self):
        return f"{self.puzzle.title} - {self.description}"


class Erratum(models.Model):
    puzzle = models.ForeignKey(Puzzle, on_delete=models.CASCADE, related_name="errata")
    text = models.TextField()
    published_at = models.DateTimeField(default=timezone.now)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Errata"

    def __str__(self):
        return f"{self.puzzle.title} - {self.created_at}"

    @mark_safe
    def render_text(self):
        return markdown.markdown(self.text).removeprefix("<p>").removesuffix("</p>")


class PuzzleAttributionsEntry(models.Model):
    puzzle = models.OneToOneField(
        Puzzle, on_delete=models.CASCADE, related_name="attributions_entry", primary_key=True
    )
    content = models.TextField()

    class Meta:
        verbose_name_plural = "Puzzle Attributions"

    @mark_safe
    def render(self):
        return markdown.markdown(self.content)


class GuessEvaluation(models.TextChoices):
    CORRECT = "correct"
    INCORRECT = "incorrect"
    INTERMEDIATE = "intermediate"
    SECRET = "secret"

    _DEFAULT_LABELS = enum.nonmember(
        {
            CORRECT: "Correct",
            INCORRECT: "Incorrect",
            INTERMEDIATE: "Intermediate answer",
            SECRET: "Secret answer",
        }
    )

    @enum.property
    def default_label(self):
        return self._DEFAULT_LABELS[self]


class Guess(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, editable=False)
    puzzle = models.ForeignKey(Puzzle, on_delete=models.CASCADE, editable=False)
    text = models.CharField(max_length=255, editable=False)
    text_normalized = models.CharField(max_length=255, editable=False)
    evaluation = models.CharField(max_length=255, choices=GuessEvaluation, editable=False)
    label = models.CharField(max_length=255, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Guesses"
        ordering = ("-created_at",)
        indexes = [
            # Index to optimize lookups of recent guesses by puzzle and user
            models.Index(
                fields=["puzzle", "user", "-created_at"], name="puzzle_user_createdat_idx"
            ),
            # Index to optimize count of incorrect guesses by puzzle and user in a time window
            models.Index(
                fields=["puzzle", "user", "evaluation", "created_at"],
                name="puzzle_user_eval_createdat_idx",
            ),
        ]

    def clean(self):
        self.text = clean_answer(self.text)
        if not self.label:
            self.label = GuessEvaluation(self.evaluation).default_label

    def to_dict(self):
        """Returns a dictionary representation of the Guess object that can be serialized as
        JSON."""
        return {
            "team": self.user.team_name,
            "puzzle": self.puzzle.title,
            "text": self.text,
            "evaluation": self.label,
            "timestamp": self.timestamp,
        }

    @property
    def timestamp(self) -> str:
        """Returns the timestamp of when the guess was created."""
        return self.created_at.isoformat()

    def __str__(self):
        return " - ".join(
            [
                self.user.team_name,
                self.puzzle.title,
                self.text,
                self.label,
            ]
        )


class Solve(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, editable=False, related_name="solves"
    )
    puzzle = models.ForeignKey(Puzzle, on_delete=models.CASCADE, editable=False)
    is_secret = models.BooleanField(default=False, editable=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("user", "puzzle", "is_secret")

    def to_dict(self):
        """Returns a dictionary representation of the Solve object that can be serialized as
        JSON."""
        return {
            "team": self.user.team_name,
            "puzzle": self.puzzle.title,
            "is_secret": self.is_secret,
            "timestamp": self.created_at.isoformat(),
        }

    def __str__(self):
        return f"{self.user.team_name} - {self.puzzle.title} - {self.created_at}"


class Finish(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, editable=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Finishes"

    def __str__(self):
        return f"{self.user.team_name} - {self.created_at}"


class UserPuzzleState(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="puzzle_state"
    )

    meta_solve_count = models.PositiveIntegerField(default=0, editable=False)
    has_supermeta_unlocked = models.BooleanField(default=False, editable=False)
    has_supermeta_solved = models.BooleanField(default=False, editable=False)
    has_supermeta_secret_solved = models.BooleanField(default=False, editable=False)
    submitted_supermeta_secret_early = models.BooleanField(default=False, editable=False)

    has_discovered_secrets = models.BooleanField(default=False, editable=False)
    secret_solve_count = models.PositiveIntegerField(default=0, editable=False)
    has_secret_meta_unlocked = models.BooleanField(default=False, editable=False)
    has_secret_meta_solved = models.BooleanField(default=False, editable=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "User-Puzzle States"

    def __str__(self):
        return f"{self.user.team_name}"

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields", None)
        if update_fields is not None:
            update_fields = set(update_fields)
            update_fields.add("updated_at")
            kwargs["update_fields"] = update_fields
        super().save(*args, **kwargs)

    @property
    def has_any_achievements(self) -> bool:
        return any(
            [
                self.has_supermeta_solved,
                self.has_supermeta_secret_solved,
                self.submitted_supermeta_secret_early,
            ]
        )


class Testsolve(models.Model):
    """Model to track testsolves made by past testers."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="testsolves"
    )
    puzzle = models.ForeignKey(Puzzle, on_delete=models.CASCADE)

    hide_solve = models.BooleanField(
        default=False,
        help_text=(
            "If true, a solve for this puzzle will not be shown on the team detail page "
            "during the live hunt."
        ),
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    __test__ = False  # Prevent pytest from trying to test this model

    class Meta:
        verbose_name = "Testsolve"
        verbose_name_plural = "Testsolves"
        unique_together = ("user", "puzzle")
        ordering = ("puzzle",)

    def __str__(self):
        return f"Testsolve: {self.user.team_name} - {self.puzzle.title}"

    def clean(self):
        super().clean()
        User = get_user_model()
        if not User.objects.filter(id=self.user_id, was_tester=True).exists():
            raise ValidationError("Testsolves can only be created for past testers.")


@dataclass(frozen=True)
class PuzzleStats:
    num_solves: int
    num_secret_solves: int
    num_any_solves: int
    num_incorrect_guesses: int

    @property
    def secret_conversion_rate(self) -> float:
        if self.num_any_solves == 0:
            return 0.0
        return self.num_secret_solves / self.num_any_solves


@dataclass(frozen=True)
class TeamStats:
    num_registered: int
    num_guessed_any: int
    num_solved_any: int
    num_up_to_date_yesterday: int
    num_up_to_date: int
    num_solved_meta_any: int
    num_unlocked_supermeta: int
    num_solved_supermeta: int
    num_discovered_secrets: int
    num_unlocked_secret_meta: int
    num_solved_secret_meta: int
    num_solved_supermeta_secret: int

    @property
    def prop_up_to_date_yesterday_of_solved_any(self) -> float:
        if self.num_solved_any == 0:
            return 0.0
        return self.num_up_to_date_yesterday / self.num_solved_any

    @property
    def prop_up_to_date_of_solved_any(self) -> float:
        if self.num_solved_any == 0:
            return 0.0
        return self.num_up_to_date / self.num_solved_any

    @property
    def prop_solved_meta_any_of_solved_any(self) -> float:
        if self.num_solved_any == 0:
            return 0.0
        return self.num_solved_meta_any / self.num_solved_any

    @property
    def prop_unlocked_supermeta_of_solved_any(self) -> float:
        if self.num_solved_any == 0:
            return 0.0
        return self.num_unlocked_supermeta / self.num_solved_any

    @property
    def prop_solved_supermeta_of_solved_any(self) -> float:
        if self.num_solved_any == 0:
            return 0.0
        return self.num_solved_supermeta / self.num_solved_any

    @property
    def prop_discovered_secrets_of_solved_any(self) -> float:
        if self.num_solved_any == 0:
            return 0.0
        return self.num_discovered_secrets / self.num_solved_any

    @property
    def prop_unlocked_secret_meta_of_discovered_secrets(self) -> float:
        if self.num_discovered_secrets == 0:
            return 0.0
        return self.num_unlocked_secret_meta / self.num_discovered_secrets

    @property
    def prop_solved_secret_meta_of_discovered_secrets(self) -> float:
        if self.num_discovered_secrets == 0:
            return 0.0
        return self.num_solved_secret_meta / self.num_discovered_secrets

    @property
    def prop_solved_supermeta_secret_of_discovered_secrets(self) -> float:
        if self.num_discovered_secrets == 0:
            return 0.0
        return self.num_solved_supermeta_secret / self.num_discovered_secrets
