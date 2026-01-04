from pathlib import PurePosixPath
from urllib.parse import urlsplit

from django.contrib import admin
from django.db.models import Count, Exists, OuterRef
from django.utils.safestring import mark_safe

from huntsite.core.admin import UneditableAsReadOnlyAdminMixin
import huntsite.puzzles.models as models


class IntermediateAnswerInline(admin.TabularInline):
    model = models.IntermediateAnswer
    extra = 0
    ordering = ("answer_normalized",)


class ClipboardDataInline(admin.TabularInline):
    model = models.ClipboardData
    extra = 0


class ExternalLinksInline(admin.StackedInline):
    model = models.ExternalLink
    extra = 0


class ErratumInline(admin.TabularInline):
    model = models.Erratum
    extra = 0


class CannedHintInline(admin.TabularInline):
    model = models.CannedHint
    extra = 0


class PuzzleAttributionsEntryInline(admin.TabularInline):
    model = models.PuzzleAttributionsEntry
    extra = 0


@admin.register(models.Puzzle)
class PuzzleAdmin(UneditableAsReadOnlyAdminMixin, admin.ModelAdmin):
    inlines = (
        IntermediateAnswerInline,
        ClipboardDataInline,
        ExternalLinksInline,
        ErratumInline,
        CannedHintInline,
        PuzzleAttributionsEntryInline,
    )
    list_display = (
        "symbol",
        "puzzle_type",
        "title_nobreak",
        "page",
        "answer_nobreak",
        "secret_answer_nobreak",
        "available_at",
        "canned_hints_available_at",
        "canned_hints_count",
        "intermediate_answers_count",
        "has_clipboard_data",
        "external_links_count",
        "errata_count",
        "guess_limit_count",
        "guess_limit_hours",
        "pdf_filename",
        "solution_pdf_filename",
        "secret_solution_pdf_filename",
    )
    list_display_links = ("title_nobreak",)
    ordering = ("order_by",)
    readonly_fields = ("page",)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        qs = qs.annotate(
            intermediate_answers_count=Count("intermediate_answers", distinct=True),
            has_clipboard_data=Exists(
                models.ClipboardData.objects.filter(puzzle_id=OuterRef("pk"))
            ),
            external_links_count=Count("external_links", distinct=True),
            canned_hints_count=Count("canned_hints", distinct=True),
            errata_count=Count("errata", distinct=True),
        )
        return qs

    @admin.display(description="", ordering="order_by")
    def symbol(self, obj):
        return obj.symbol

    @admin.display(description="Title", ordering="title")
    @mark_safe
    def title_nobreak(self, obj):
        return f'<span style="white-space: nowrap;">{obj.title}</span>'

    @admin.display(description="View", ordering="order_by")
    @mark_safe
    def page(self, obj):
        return (
            f'<a href="{obj.get_absolute_url()}" style="font-weight: 500;" target="_blank">'
            'View&nbsp;<i class="bi bi-box-arrow-up-right"></i>'
            "</a>"
        )

    @admin.display(description="Answer", ordering="answer")
    @mark_safe
    def answer_nobreak(self, obj):
        return f'<span style="white-space: nowrap;">{obj.answer}</span>'

    @admin.display(description="Secret Answer", ordering="secret_answer")
    @mark_safe
    def secret_answer_nobreak(self, obj):
        return f'<span style="white-space: nowrap;">{obj.secret_answer}</span>'

    @admin.display(description="Intermediates", ordering="intermediate_answers_count")
    def intermediate_answers_count(self, obj):
        return obj.intermediate_answers_count if obj.intermediate_answers_count else ""

    @admin.display(description="Canned Hints", ordering="canned_hints_count")
    def canned_hints_count(self, obj):
        return obj.canned_hints_count if obj.canned_hints_count else ""

    @admin.display(description="Links", ordering="external_links_count")
    def external_links_count(self, obj):
        return obj.external_links_count if obj.external_links_count else ""

    @admin.display(description="Errata", ordering="errata_count")
    def errata_count(self, obj):
        return obj.errata_count if obj.errata_count else ""

    @admin.display(description="Clipboard", ordering="has_clipboard_data")
    @mark_safe
    def has_clipboard_data(self, obj):
        return "☑️" if obj.has_clipboard_data else ""

    @admin.display(description="PDF Filename")
    @mark_safe
    def pdf_filename(self, obj):
        # Parse obj.pdf_url to get path
        path = PurePosixPath(urlsplit(obj.pdf_url).path)
        return f'<span style="white-space: nowrap;">{path.name}</span>'

    @admin.display(description="Solution PDF Filename")
    @mark_safe
    def solution_pdf_filename(self, obj):
        # Parse obj.solution_pdf_url to get path
        path = PurePosixPath(urlsplit(obj.solution_pdf_url).path)
        return f'<span style="white-space: nowrap;">{path.name}</span>'

    @admin.display(description="Secret Solution PDF Filename")
    @mark_safe
    def secret_solution_pdf_filename(self, obj):
        # Parse obj.secret_solution_pdf_url to get path
        path = PurePosixPath(urlsplit(obj.secret_solution_pdf_url).path)
        return f'<span style="white-space: nowrap;">{path.name}</span>'

    def get_fieldsets(self, request, obj=None):
        fs = [(None, {"fields": ("page",) + models.Puzzle._BASE_FIELDS})]
        for puzzle_type, fields in [
            (models.PuzzleType.FEEDER, models.Puzzle._FEEDER_REQUIRED_FIELDS),
            (models.PuzzleType.META, models.Puzzle._META_REQUIRED_FIELDS),
            (models.PuzzleType.SECRET_META, models.Puzzle._SECRET_META_REQUIRED_FIELDS),
            (models.PuzzleType.SUPERMETA, models.Puzzle._SUPERMETA_REQUIRED_FIELDS),
        ]:
            if obj.puzzle_type == puzzle_type:
                fs.append((f"{puzzle_type.label} details".upper(), {"fields": fields}))
        return fs


@admin.register(models.Guess)
class GuessAdmin(UneditableAsReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("id", "user", "puzzle", "text", "evaluation", "created_at")
    list_filter = ("puzzle", "evaluation")
    search_fields = ("user__username",)
    ordering = ("-created_at",)


@admin.register(models.Solve)
class SolveAdmin(UneditableAsReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("id", "user", "puzzle", "created_at")
    list_filter = ("puzzle",)
    search_fields = ("user__username",)
    ordering = ("-created_at",)


@admin.register(models.Finish)
class FinishAdmin(UneditableAsReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("id", "user", "created_at")
    search_fields = ("user__username",)
    ordering = ("-created_at",)


@admin.register(models.UserPuzzleState)
class UserPuzzleStateAdmin(UneditableAsReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("id", "user", "created_at")
    search_fields = ("user__username",)
    ordering = ("-created_at",)
