from django.contrib import admin
from django.db.models import F, IntegerField, Value
from django.db.models.functions import Coalesce
from django.utils.safestring import mark_safe

from huntsite.core.admin import UneditableAsReadOnlyAdminMixin
import huntsite.puzzles.models as models


class IntermediateAnswerInline(admin.TabularInline):
    model = models.IntermediateAnswer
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


class FeederInfoInline(admin.StackedInline):
    model = models.FeederInfo
    extra = 0
    can_delete = False


@admin.register(models.FeederPuzzle)
class FeederPuzzleAdmin(UneditableAsReadOnlyAdminMixin, admin.ModelAdmin):
    inlines = (
        IntermediateAnswerInline,
        FeederInfoInline,
        ClipboardDataInline,
        ExternalLinksInline,
        ErratumInline,
        CannedHintInline,
        PuzzleAttributionsEntryInline,
    )
    list_display = ("calendar_day", "title", "answer")
    list_display_links = ("title",)
    ordering = ("feeder_info__calendar_day",)

    @admin.display(description="Day", ordering="feeder_info__calendar_day")
    @mark_safe
    def calendar_day(self, obj):
        return obj.feeder_info.calendar_day


class MetaInfoInline(admin.StackedInline):
    model = models.MetaInfo
    extra = 0
    can_delete = False


@admin.register(models.MetaPuzzle)
class MetaPuzzleAdmin(UneditableAsReadOnlyAdminMixin, admin.ModelAdmin):
    inlines = (
        IntermediateAnswerInline,
        MetaInfoInline,
        ClipboardDataInline,
        ExternalLinksInline,
        ErratumInline,
        CannedHintInline,
        PuzzleAttributionsEntryInline,
    )
    list_display = ("order_by", "icon", "title", "answer")
    list_display_links = ("title",)
    ordering = ("meta_info__order_by",)

    @admin.display(description="Order by")
    def order_by(self, obj):
        return obj.meta_info.order_by

    @admin.display(description="Icon")
    @mark_safe
    def icon(self, obj):
        return obj.meta_info.icon


class SecretMetaInfoInline(admin.StackedInline):
    model = models.SecretMetaInfo
    extra = 0
    can_delete = False


@admin.register(models.SecretMetaPuzzle)
class SecretMetaPuzzleAdmin(UneditableAsReadOnlyAdminMixin, admin.ModelAdmin):
    inlines = (
        IntermediateAnswerInline,
        SecretMetaInfoInline,
        ClipboardDataInline,
        ExternalLinksInline,
        ErratumInline,
        CannedHintInline,
        PuzzleAttributionsEntryInline,
    )
    list_display = ("icon", "title", "answer")
    list_display_links = ("title",)

    @admin.display(description="Icon")
    @mark_safe
    def icon(self, obj):
        return obj.secret_meta_info.icon


class SuperMetaInfoInline(admin.StackedInline):
    model = models.SuperMetaInfo
    extra = 0
    can_delete = False


@admin.register(models.SuperMetaPuzzle)
class SuperMetaPuzzleAdmin(UneditableAsReadOnlyAdminMixin, admin.ModelAdmin):
    inlines = (
        IntermediateAnswerInline,
        SuperMetaInfoInline,
        ClipboardDataInline,
        ExternalLinksInline,
        ErratumInline,
        CannedHintInline,
        PuzzleAttributionsEntryInline,
    )
    list_display = ("icon", "title", "answer")
    list_display_links = ("title",)

    @admin.display(description="Icon")
    @mark_safe
    def icon(self, obj):
        return obj.meta_info.icon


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
