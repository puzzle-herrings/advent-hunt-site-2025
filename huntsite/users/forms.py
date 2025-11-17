from allauth.account.forms import SignupForm as AllAuthSignupForm
from allauth.utils import set_form_field_order
from crispy_bulma.layout import FormGroup, Submit
from crispy_forms.helper import FormHelper
from crispy_forms.layout import HTML, Field, Layout
from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django_admin_action_forms import AdminActionForm

from huntsite.users import models


class SignupForm(AllAuthSignupForm):
    if settings.CF_TURNSTILE_ENABLE:
        from django_cf_turnstile.fields import TurnstileCaptchaField

        cf_turnstile = TurnstileCaptchaField(label="Turnstile")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].help_text = (
            "(Private) We will only ever use your email to contact you for "
            "purposes related directly to the hunt."
        )
        self.fields["username"].help_text = "(Private) Used only for logging in."
        self.fields["team_name"] = models.User.team_name.field.formfield(
            validators=[models.validate_team_name]
        )
        self.fields["team_name"].label = "Team Name"
        self.fields["team_name"].help_text = "(Public) How your team will be displayed."

        # Add team_name after username
        field_order = list(self.fields.keys())
        field_order.insert(field_order.index("username") + 1, "team_name")

        # Add Cloudflare Turnstile if enabled
        # Conditionally add Turnstile
        if settings.CF_TURNSTILE_ENABLE:
            # Move captcha to the end
            field_order.remove("cf_turnstile")
            field_order.append("cf_turnstile")

        set_form_field_order(self, field_order)

    def clean_team_name(self):
        value = self.cleaned_data.get("team_name", "")
        normalized, compare_key = models.normalize_team_name(value)
        if models.User.objects.filter(team_name_compare=compare_key).exists():
            raise forms.ValidationError("A team with that name already exists.")
        return normalized


class TeamProfileUpdateForm(forms.Form):
    team_name = models.User.team_name.field.formfield(validators=[models.validate_team_name])
    members = models.TeamProfile.members.field.formfield()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper(self)
        self.helper.form_id = "team-profile-update-form"
        self.helper.attrs = {
            "hx-post": ".",
            "hx-target": "#team-profile-update-form",
            "hx-swap": "outerHTML",
        }
        self.helper.layout = Layout(
            Field("team_name"),
            Field("members"),
            FormGroup(
                Submit("save", "Save", css_class="is-primary"),
                HTML('<p class="htmx-indicator loading-indicator is-size-4">❄</p>'),
                css_class="is-align-items-center",
            ),
        )

    _SUCCESS_MESSAGE = '&nbsp;<i class="bi bi-check-circle"></i> Profile updated successfully.'
    _NO_CHANGES_MESSAGE = (
        '&nbsp;<i class="bi bi-exclamation-triangle"></i> You didn\'t enter any changes.'
    )

    def add_success_message(self):
        self.helper.layout[-1].fields.append(HTML(self._SUCCESS_MESSAGE))

    def add_no_changes_message(self):
        self.helper.layout[-1].fields.append(HTML(self._NO_CHANGES_MESSAGE))

    def clean_team_name(self):
        value = self.cleaned_data["team_name"]
        normalized, compare_key = models.normalize_team_name(value)

        # Allow unchanged values based on compare key using provided initial data
        initial_team_name = self.initial.get("team_name")
        if initial_team_name is not None:
            _, initial_compare = models.normalize_team_name(initial_team_name)
            if compare_key == initial_compare:
                return normalized

        if models.User.objects.filter(team_name_compare=compare_key).exists():
            raise forms.ValidationError("A team with that name already exists.")
        return normalized


class UsernameUpdateForm(forms.ModelForm):
    class Meta:
        model = models.User
        fields = ["username"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper(self)
        self.helper.form_id = "username-update-form"
        self.helper.layout.append(
            FormGroup(
                Submit("save", "Save", css_class="is-primary"),
                HTML('<p class="htmx-indicator loading-indicator is-size-4">❄</p>'),
                css_class="is-align-items-center",
            ),
        )
        self.helper.attrs = {
            "hx-post": ".",
            "hx-target": "#username-update-form",
            "hx-swap": "outerHTML",
        }

    _SUCCESS_MESSAGE = '&nbsp;<i class="bi bi-check-circle"></i> Username updated successfully.'
    _NO_CHANGES_MESSAGE = (
        '&nbsp;<i class="bi bi-exclamation-triangle"></i> You didn\'t enter any changes.'
    )

    def add_success_message(self):
        self.helper.layout[-1].fields.append(HTML(self._SUCCESS_MESSAGE))

    def add_no_changes_message(self):
        self.helper.layout[-1].fields.append(HTML(self._NO_CHANGES_MESSAGE))


class SendEmailAdminForm(AdminActionForm):
    subject = forms.CharField(max_length=255)
    message = forms.CharField(
        widget=forms.Textarea, help_text="The body of the email in markdown."
    )

    class Meta:
        list_objects = True


class SendEmailToAddressesAdminForm(AdminActionForm):
    """Form that accepts a list of email addresses to send to."""

    email_addresses = forms.CharField(
        widget=forms.Textarea,
        help_text="Enter one email address per line.",
    )
    subject = forms.CharField(max_length=255)
    message = forms.CharField(
        widget=forms.Textarea, help_text="The body of the email in markdown."
    )

    class Meta:
        list_objects = False

    def clean_email_addresses(self):
        data = self.cleaned_data["email_addresses"]
        emails = []
        invalid = []
        for raw in data.splitlines():
            email = raw.strip()
            if not email:
                continue
            try:
                validate_email(email)
            except ValidationError:
                invalid.append(email)
            else:
                emails.append(email)

        if invalid:
            raise forms.ValidationError(f"These addresses are not valid: {', '.join(invalid)}")
        if not emails:
            raise forms.ValidationError("Please enter at least one email address.")
        return emails
