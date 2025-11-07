from django.contrib import admin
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
    list_display = ("symbol", "puzzle_type", "title", "page", "answer", "secret_answer")
    list_display_links = ("title",)
    ordering = ("order_by",)
    readonly_fields = ("page",)

    @admin.display(description="View puzzle", ordering="order_by")
    @mark_safe
    def page(self, obj):
        return (
            f'<a href="{obj.get_absolute_url()}" style="font-weight: 500;" target="_blank">'
            'View puzzle <i class="bi bi-box-arrow-up-right"></i>'
            "</a>"
        )

    @admin.display(description="Symbol", ordering="order_by")
    @mark_safe
    def symbol(self, obj):
        return obj.symbol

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
