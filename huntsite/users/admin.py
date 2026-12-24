from allauth.account.admin import EmailAddressAdmin as AllAuthEmailAddressAdmin
from allauth.account.models import EmailAddress
from django.contrib import admin, messages
from django.db.models import Count
from django_admin_action_forms import action_with_form
from django_no_queryset_admin_actions import NoQuerySetAdminActionsMixin

from huntsite.core.admin import UneditableAsReadOnlyAdminMixin
import huntsite.puzzles.models as puzzle_models
from huntsite.users.forms import SendEmailAdminForm, SendEmailToAddressesAdminForm
import huntsite.users.models as models
from huntsite.users.services import (
    email_address_select_all_active,
    send_email,
    user_clear_password,
    user_deactivate,
)


@admin.action(description="Deactivate selected users")
def deactivate_users(modeladmin, request, queryset):
    for user in queryset:
        user_deactivate(user)


@admin.action(description="Clear password for selected users")
def clear_user_passwords(modeladmin, request, queryset):
    for user in queryset:
        user_clear_password(user)


@admin.register(models.User)
class UserAdmin(UneditableAsReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "username",
        "email_display",
        "team_name",
        "is_tester",
        "is_supertester",
        "is_organizer",
        "is_staff",
        "is_active",
        "last_login",
        "date_joined",
    )
    list_filter = ("is_tester", "is_supertester", "is_organizer", "is_staff", "is_active")
    search_fields = ("username", "email", "team_name")
    ordering = ("-date_joined",)
    actions = [clear_user_passwords, deactivate_users]

    @admin.display(description="Email")
    def email_display(self, obj):
        email = obj.email
        if email.endswith("@deactivated.adventhunt.com"):
            return email.replace("@deactivated.adventhunt.com", "")
        return obj.email


@admin.register(models.TeamProfile)
class TeamProfileAdmin(UneditableAsReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("user", "team_name")
    list_select_related = ("user",)
    search_fields = ("user__username", "user__email", "user__team_name")
    ordering = ("-created_at",)

    @admin.display(description="Team Name")
    def team_name(self, obj):
        return obj.user.team_name


@action_with_form(SendEmailAdminForm, description="Send email to selected email addresses")
def send_email_to_selected(modeladmin, request, queryset, data):
    recipients = list(queryset.values_list("email", flat=True))
    send_email(subject=data["subject"], message=data["message"], recipient_list=recipients)
    modeladmin.message_user(request, f"Queued emails to selected {len(recipients)} addresses.")


@action_with_form(SendEmailAdminForm, description="Send email to all email addresses")
def send_email_to_all(modeladmin, request, data):
    queryset = email_address_select_all_active()
    recipients = list(queryset.values_list("email", flat=True))
    send_email(subject=data["subject"], message=data["message"], recipient_list=recipients)
    modeladmin.message_user(request, f"Queued emails to all ({len(recipients)}) addresses.")


admin.site.unregister(EmailAddress)  # Unregister allauth's default admin


@admin.register(EmailAddress)
class EmailAddressAdmin(NoQuerySetAdminActionsMixin, AllAuthEmailAddressAdmin):
    actions = AllAuthEmailAddressAdmin.actions + [send_email_to_selected, send_email_to_all]
    no_queryset_actions = [send_email_to_all]


@action_with_form(SendEmailToAddressesAdminForm, description="Send email to given email addresses")
def send_email_to_addresses(modeladmin, request, data):
    email_addresses = data["email_addresses"]
    send_email(subject=data["subject"], message=data["message"], recipient_list=email_addresses)
    modeladmin.message_user(request, f"Queued emails to {len(email_addresses)} addresses.")


@admin.action(description="Resend email to failed recipients")
def resend_email_to_failed_recipients(modeladmin, request, queryset):
    records = list(queryset)
    if len(records) != 1:
        modeladmin.message_user(
            request,
            "Please select only one email record at a time to resend emails.",
            level=messages.ERROR,
        )
        return
    email_record = records[0]
    succeeded_set = set(email_record.succeeded)
    recipients = [address for address in email_record.recipients if address not in succeeded_set]
    if recipients:
        send_email(
            subject=email_record.subject,
            message=email_record.message,
            recipient_list=recipients,
        )
        modeladmin.message_user(
            request, f"Queued emails to selected {len(recipients)} recipients."
        )
    else:
        modeladmin.message_user(
            request, "No failed recipients to resend to.", level=messages.ERROR
        )


@admin.register(models.EmailRecord)
class EmailRecordAdmin(
    UneditableAsReadOnlyAdminMixin, NoQuerySetAdminActionsMixin, admin.ModelAdmin
):
    list_display = (
        "subject",
        "recipients_count",
        "succeeded_count",
        "created_at",
        "finished_at",
    )
    ordering = ("-created_at",)
    actions = [send_email_to_addresses, resend_email_to_failed_recipients]
    no_queryset_actions = [send_email_to_addresses]

    @admin.display(description="Recipients")
    def recipients_csv(self, obj):
        return ", ".join(obj.recipients)

    @admin.display(description="Succeeded")
    def succeeded_csv(self, obj):
        return ", ".join(obj.succeeded)

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        replace_fields_map = {
            "recipients": "recipients_csv",
            "succeeded": "succeeded_csv",
        }
        return tuple(replace_fields_map.get(field, field) for field in fields)


class TestsolveInline(admin.TabularInline):
    model = puzzle_models.Testsolve
    show_change_link = False
    extra = 0

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if db_field.name == "puzzle":
            formfield.widget.can_add_related = False
            formfield.widget.can_change_related = False
            formfield.widget.can_view_related = False
        return formfield


@admin.register(models.PastTester)
class PastTesterAdmin(UneditableAsReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("username", "email", "team_name", "was_tester", "testsolves_count")
    search_fields = ("username", "email", "team_name")

    fields = ("username", "email", "team_name")
    readonly_fields = ("username", "email", "team_name")

    inlines = [TestsolveInline]

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        qs = qs.annotate(
            testsolves_count=Count("testsolves", distinct=True),
        )
        return qs

    @admin.display(description="Testsolves", ordering="testsolves_count")
    def testsolves_count(self, obj):
        return obj.testsolves_count if obj.testsolves_count else ""
