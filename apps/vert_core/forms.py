from django import forms

from .models import Medication, Owner, Pet, Visit


INPUT_CLASS = "form-input"
TEXTAREA_CLASS = "form-input form-input--textarea"
CHECKBOX_CLASS = "form-checkbox"


class StyledModelForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault("class", CHECKBOX_CLASS)
                continue
            css_class = TEXTAREA_CLASS if isinstance(widget, forms.Textarea) else INPUT_CLASS
            existing_class = widget.attrs.get("class", "")
            widget.attrs["class"] = f"{existing_class} {css_class}".strip()
            if isinstance(widget, (forms.DateInput, forms.DateTimeInput)):
                widget.attrs["type"] = "date"


class OwnerForm(StyledModelForm):
    class Meta:
        model = Owner
        fields = [
            "first_name",
            "last_name",
            "email",
            "phone",
            "address",
            "emergency_contact_name",
            "emergency_contact_phone",
            "notes",
        ]
        widgets = {
            "address": forms.Textarea(attrs={"rows": 3}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }


class PetForm(StyledModelForm):
    class Meta:
        model = Pet
        fields = (
            "name", "species", "adopted", "breed", "sex", "date_of_birth",
            "is_birth_date_estimated", "age", "weight_lbs", "color_markings",
            "reproductive_status", "microchip_status", "microchip_id", "notes",
        )
        widgets = {"date_of_birth": forms.DateInput()}


class VisitForm(StyledModelForm):
    class Meta:
        model = Visit
        fields = (
            "entry_type", "status", "occurred_at", "reason", "presenting_concern",
            "examination_findings", "diagnostic_results", "assessment",
            "treatment", "follow_up", "notes",
        )
        widgets = {"occurred_at": forms.DateTimeInput()}


class MedicationForm(StyledModelForm):
    class Meta:
        model = Medication
        fields = ("name", "directions", "status", "started_on", "ended_on")
        widgets = {"started_on": forms.DateInput(), "ended_on": forms.DateInput()}
