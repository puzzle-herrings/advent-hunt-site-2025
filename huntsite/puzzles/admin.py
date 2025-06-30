from django.contrib import admin
from django.utils.safestring import mark_safe

from huntsite.core.admin import UneditableAsReadOnlyAdminMixin
import huntsite.puzzles.models as models


class IntermediateAnswerInline(admin.TabularInline):
    model = models.IntermediateAnswer
    extra = 0


class AdventCalendarEntryInline(admin.TabularInline):
    model = models.AdventCalendarEntry


class MetaPuzzleInfoInline(admin.TabularInline):
    model = models.MetapuzzleInfo
    extra = 0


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
    # form = PuzzleAdminForm
    inlines = (
        AdventCalendarEntryInline,
        IntermediateAnswerInline,
        MetaPuzzleInfoInline,
        ClipboardDataInline,
        ExternalLinksInline,
        ErratumInline,
        CannedHintInline,
        PuzzleAttributionsEntryInline,
    )
    list_display = (
        "title",
        "answer",
        "calendar_entry_day",
        "meta_icon",
        "is_final",
        "available_at",
        "is_available",
    )
    ordering = ("calendar_entry__day",)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.with_calendar_entry()

    @admin.display(description="Day")
    def calendar_entry_day(self, obj):
        return obj.calendar_entry.day

    @admin.display(description="Meta")
    @mark_safe
    def meta_icon(self, obj):
        return obj.meta_info.icon if obj.meta_info else None

    @admin.display(description="Final")
    def is_final(self, obj):
        return obj.meta_info.is_final if (obj.meta_info and obj.meta_info.is_final) else None


@admin.register(models.MetapuzzleInfo)
class MetapuzzleInfoAdmin(UneditableAsReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("puzzle", "calendar_entry_day", "icon_safe")
    ordering = ("puzzle__calendar_entry__day",)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.select_related("puzzle__calendar_entry")

    @admin.display(description="Calendar Entry Day")
    def calendar_entry_day(self, obj):
        return obj.puzzle.calendar_entry.day

    @admin.display(description="Icon")
    @mark_safe
    def icon_safe(self, obj):
        return obj.icon


@admin.register(models.PuzzleAttributionsEntry)
class PuzzleAttributionsEntryAdmin(UneditableAsReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("puzzle", "calendar_entry_day")
    ordering = ("puzzle__calendar_entry__day",)

    @admin.display(description="Calendar Entry Day")
    def calendar_entry_day(self, obj):
        return obj.puzzle.calendar_entry.day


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


@admin.register(models.AdventCalendarEntry)
class AdventCalendarEntryAdmin(UneditableAsReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("day", "puzzle")
    ordering = ("day",)
