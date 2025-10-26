from datetime import datetime, timezone

from crispy_bulma.layout import Button, FormGroup, Submit
from crispy_forms.helper import FormHelper
from crispy_forms.layout import HTML, Field, Layout
from django import forms
from django.urls import reverse


class TimeTravelForm(forms.Form):
    date = forms.DateField(
        label="Date",
        input_formats=["%Y-%m-%d"],
        widget=forms.TextInput(attrs={"type": "date"}),
    )
    time = forms.TimeField(
        label="Time",
        initial="11:00",
        input_formats=["%H:%M"],
        widget=forms.TextInput(attrs={"type": "time"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.helper = FormHelper()
        self.helper.form_id = "time-travel-form"
        self.helper.attrs = {"hx-post": reverse("time_travel_set"), "class": "block"}
        self.helper.layout = Layout(
            FormGroup(
                Field("date"),
                Field("time"),
                HTML('<div><p class="help">(UTC)</p></div>'),
                Submit("submit", "Time Travel", css_class="is-primary"),
                Button(
                    "Return",
                    css_class="is-primary",
                    hx_trigger="click",
                    hx_post=reverse("time_travel_reset"),
                ),
                css_class="is-flex is-align-items-center",
            )
        )

    def clean(self):
        cleaned_data = super().clean()
        date = cleaned_data.get("date")
        time = cleaned_data.get("time")
        if date and time:
            cleaned_data["time_travel_to"] = datetime.combine(date, time, tzinfo=timezone.utc)
        return cleaned_data
