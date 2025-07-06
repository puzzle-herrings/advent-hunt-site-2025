import datetime
import enum

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Count, Subquery, Value
from django.db.models.functions import Coalesce
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.urls import reverse
from django.utils import timezone
import markdown

from huntsite.puzzles.utils import clean_answer, normalize_answer


class PuzzleQuerySet(models.QuerySet):
    """Custom QuerySet for the Puzzle model with some useful methods."""

    def with_canned_hints(self, as_of: datetime.datetime | None = None):
        as_of = as_of or timezone.now()
        return self.prefetch_related(
            models.Prefetch(
                "canned_hints",
                queryset=CannedHint.objects.filter(
                    puzzle__canned_hints_available_at__lte=as_of
                ).order_by("order_by"),
            )
        )

    def with_clipboard_data(self):
        return self.select_related("clipboard_data")

    def with_external_links(self):
        return self.prefetch_related(
            models.Prefetch("external_links", queryset=ExternalLink.objects.order_by("order_by"))
        )

    def with_errata(self):
        return self.prefetch_related(
            models.Prefetch("errata", queryset=Erratum.objects.order_by("-published_at"))
        )

    def with_solves_by_user(self, user):
        if user.is_anonymous:
            return self.annotate(is_solved=models.Value(False, output_field=models.BooleanField()))
        return self.annotate(
            is_solved=models.Exists(Solve.objects.filter(user=user, puzzle=models.OuterRef("pk")))
        )

    def with_attributions_entry(self):
        return self.select_related("attributions_entry")

    def with_solve_stats(self):
        solves_count = (
            Solve.objects.filter(puzzle=models.OuterRef("pk"))
            .filter(
                user__is_active=True,
                user__is_staff=False,
                user__is_tester=False,
            )
            .values("puzzle")
            .annotate(c=Count("*"))
            .values("c")
        )
        return self.annotate(num_solves=Coalesce(Subquery(solves_count), Value(0)))

    def with_guess_stats(
        self,
        annotate_name="num_guesses",
        filter_evaluations: list["GuessEvaluation"] | None = None,
    ):
        guesses = Guess.objects.filter(puzzle=models.OuterRef("pk")).filter(
            user__is_active=True,
            user__is_staff=False,
            user__is_tester=False,
        )
        if filter_evaluations is not None:
            guesses = guesses.filter(evaluation__in=filter_evaluations)
        guesses_count = guesses.values("puzzle").annotate(c=Count("*")).values("c")
        annotation = {annotate_name: Coalesce(Subquery(guesses_count), Value(0))}
        return self.annotate(**annotation)


class Puzzle(models.Model):
    title = models.CharField(max_length=255)
    slug = models.SlugField(unique=True)

    answer = models.CharField(max_length=255)
    answer_normalized = models.CharField(max_length=255, editable=False)

    pdf_url = models.URLField()
    solution_pdf_url = models.URLField(blank=True)

    canned_hints_available_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = PuzzleQuerySet.as_manager()

    class Meta:
        default_manager_name = "objects"

    def __str__(self):
        return self.title

    @property
    def order_by(self):
        """Return the order by value for sorting across puzzle types."""
        if self.feeder_info:
            return self.feeder_info.calendar_day
        elif self.meta_info:
            return 100 + self.meta_info.order_by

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
        self.answer = clean_answer(self.answer)

    def save(self, *args, **kwargs):
        self.answer_normalized = normalize_answer(self.answer)
        super().save(*args, **kwargs)


class IntermediateAnswer(models.Model):
    puzzle = models.ForeignKey(
        Puzzle, on_delete=models.CASCADE, related_name="intermediate_answers"
    )
    answer = models.CharField(max_length=255)
    answer_normalized = models.CharField(max_length=255, editable=False)
    label = models.CharField(max_length=255, blank=True, help_text="Label shown in guesses table.")
    message = models.TextField(blank=True, help_text="Message shown when this answer is guessed.")

    def clean(self):
        self.answer = clean_answer(self.answer)

    def save(self, *args, **kwargs):
        self.answer_normalized = normalize_answer(self.answer)
        super().save(*args, **kwargs)


class BasePuzzleTypeInfo(models.Model):
    """Base class for puzzle type info models."""

    puzzle: models.OneToOneField

    class Meta:
        abstract = True

    def clean(self):
        super().clean()
        for model in PUZZLE_TYPE_INFO_MODELS:
            if model is self.__class__:
                continue
            if model.objects.filter(puzzle=self.puzzle).exists():
                raise ValidationError(
                    {"puzzle": f"This puzzle already has a {model._meta.verbose_name}."}
                )


class FeederInfo(BasePuzzleTypeInfo):
    puzzle = models.OneToOneField(Puzzle, on_delete=models.CASCADE, related_name="feeder_info")
    calendar_day = models.IntegerField(
        default=-1, help_text="Day of the advent calendar for this puzzle."
    )
    available_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name_plural = "Feeder Info"

    @property
    def is_available(self):
        return self.available_at <= timezone.now()


class FeederPuzzleQuerySet(PuzzleQuerySet):
    def filter_available_at(self, dt: datetime.datetime):
        return self.filter(feeder_info__available_at__lte=dt)


class FeederPuzzleManager(models.Manager):
    """Custom Manager for the Puzzle model that only returns puzzles that are feeder puzzles."""

    def get_queryset(self) -> models.QuerySet:
        return (
            super().get_queryset().filter(feeder_info__isnull=False).select_related("feeder_info")
        )


class FeederPuzzle(Puzzle):
    objects = FeederPuzzleManager.from_queryset(FeederPuzzleQuerySet)()

    class Meta:
        proxy = True
        verbose_name = "Feeder puzzle"
        verbose_name_plural = "Feeder puzzles"

    @property
    def symbol(self):
        return str(self.feeder_info.calendar_day)

    @property
    def order_by(self):
        return self.feeder_info.calendar_day


class MetaInfo(BasePuzzleTypeInfo):
    puzzle = models.OneToOneField(Puzzle, on_delete=models.CASCADE, related_name="meta_info")
    icon = models.CharField(max_length=255, blank=False)
    order_by = models.IntegerField(default=0)

    class Meta:
        verbose_name_plural = "Meta Info"


class MetaPuzzleManager(models.Manager):
    """Custom Manager for the Puzzle model that only returns puzzles that are metapuzzles."""

    def get_queryset(self) -> models.QuerySet:
        return super().get_queryset().filter(meta_info__isnull=False).select_related("meta_info")


class MetaPuzzle(Puzzle):
    objects = MetaPuzzleManager.from_queryset(PuzzleQuerySet)()

    class Meta:
        proxy = True
        verbose_name = "Metapuzzle"
        verbose_name_plural = "Metapuzzles"

    @property
    def symbol(self):
        return self.meta_info.icon

    @property
    def order_by(self):
        return 100 + self.meta_info.order_by


class SecretMetaInfo(BasePuzzleTypeInfo):
    puzzle = models.OneToOneField(
        Puzzle, on_delete=models.CASCADE, related_name="secret_meta_info"
    )
    icon = models.CharField(max_length=255, blank=False)
    _singleton = models.BooleanField(default=True, editable=False, unique=True)

    class Meta:
        verbose_name_plural = "Secret Meta Info"


class SecretMetaPuzzleQuerySet(PuzzleQuerySet):
    def get_singleton(self):
        return self.filter(secret_meta_info__isnull=False).get(secret_meta_info___singleton=True)


class SecretMetaPuzzleManager(models.Manager):
    """Custom Manager for the Puzzle model that only returns puzzles that are metapuzzles."""

    def get_queryset(self) -> models.QuerySet:
        return (
            super()
            .get_queryset()
            .filter(secret_meta_info__isnull=False)
            .select_related("secret_meta_info")
        )


class SecretMetaPuzzle(Puzzle):
    objects = SecretMetaPuzzleManager.from_queryset(SecretMetaPuzzleQuerySet)()

    class Meta:
        proxy = True
        verbose_name = "Secret Metapuzzle"
        verbose_name_plural = "Secret Metapuzzle"

    @property
    def symbol(self):
        return self.secret_meta_info.icon

    @property
    def order_by(self):
        return 200


class SuperMetaInfo(BasePuzzleTypeInfo):
    puzzle = models.OneToOneField(Puzzle, on_delete=models.CASCADE, related_name="supermeta_info")
    icon = models.CharField(max_length=255, blank=False)
    _singleton = models.BooleanField(default=True, editable=False, unique=True)

    class Meta:
        verbose_name_plural = "Super Meta Info"


class SuperMetaPuzzleQuerySet(PuzzleQuerySet):
    def get_singleton(self):
        return self.filter(supermeta_info__isnull=False).get(supermeta_info___singleton=True)


class SuperMetaPuzzleManager(models.Manager):
    """Custom Manager for the Puzzle model that only returns puzzles that are metapuzzles."""

    def get_queryset(self) -> models.QuerySet:
        return (
            super()
            .get_queryset()
            .filter(supermeta_info__isnull=False)
            .select_related("supermeta_info")
        )


class SuperMetaPuzzle(Puzzle):
    objects = SuperMetaPuzzleManager.from_queryset(SuperMetaPuzzleQuerySet)()

    class Meta:
        proxy = True
        verbose_name = "Supermeta Puzzle"
        verbose_name_plural = "Supermeta Puzzle"

    @property
    def symbol(self):
        return self.supermeta_info.icon

    @property
    def order_by(self):
        return 300


PUZZLE_TYPE_INFO_MODELS = [FeederInfo, MetaInfo, SecretMetaInfo, SuperMetaInfo]


class CannedHint(models.Model):
    puzzle = models.ForeignKey(Puzzle, on_delete=models.CASCADE, related_name="canned_hints")
    keywords = models.CharField(max_length=255, blank=False)
    text = models.TextField()
    order_by = models.IntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def render_keywords(self):
        return markdown.markdown(self.keywords).removeprefix("<p>").removesuffix("</p>")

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


class PuzzleAttributionsEntry(models.Model):
    puzzle = models.OneToOneField(
        Puzzle, on_delete=models.CASCADE, related_name="attributions_entry", primary_key=True
    )
    content = models.TextField()

    class Meta:
        verbose_name_plural = "Puzzle Attributions"

    def render(self):
        return markdown.markdown(self.content)


class GuessEvaluation(models.TextChoices):
    CORRECT = "correct"
    INCORRECT = "incorrect"
    INTERMEDIATE = "intermediate"

    _DEFAULT_LABELS = enum.nonmember(
        {
            CORRECT: "Correct",
            INCORRECT: "Incorrect",
            INTERMEDIATE: "Intermediate answer",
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

    def clean(self):
        self.text = clean_answer(self.text)
        if not self.label:
            self.label = GuessEvaluation(self.evaluation).default_label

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
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, editable=False)
    puzzle = models.ForeignKey(Puzzle, on_delete=models.CASCADE, editable=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("user", "puzzle")

    def to_dict(self):
        """Returns a dictionary representation of the Solve object that can be serialized as
        JSON."""
        return {
            "team": self.user.team_name,
            "puzzle": self.puzzle.title,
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

    has_secret_meta_unlocked = models.BooleanField(default=False)
    has_supermeta_unlocked = models.BooleanField(default=False)

    is_finished = models.BooleanField(default=False, editable=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "User–Puzzle States"

    def __str__(self):
        return f"{self.user.team_name}"


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_user_puzzle_state(sender, instance, created, **kwargs):
    if created:
        user_puzzle_state = UserPuzzleState(user=instance)
        user_puzzle_state.full_clean()
        user_puzzle_state.save()
