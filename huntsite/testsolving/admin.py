from django.contrib import admin

from huntsite.core.admin import UneditableAsReadOnlyAdminMixin
import huntsite.testsolving.models as models


@admin.register(models.OrganizerDashboardPermission)
class OrganizerDashboardPermissionAdmin(UneditableAsReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("user", "created_at")
    search_fields = ("user__username",)

    autocomplete_fields = ("user",)
