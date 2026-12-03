"""Tests for styling on the retained model forms."""

from django import forms
from django.db import models
from django.test import SimpleTestCase
from django.test.utils import isolate_apps

from .forms import StyledModelForm


class StyledModelFormTests(SimpleTestCase):
    @isolate_apps("apps.vert_core")
    def test_checkbox_textarea_date_cfg_path(self):
        # CFG: 1 -> 2 -> 3 -> 4 -> 5 -> 2 -> 3 -> 4 -> 6 -> 7 -> 9 -> 10
        #      -> 2 -> 3 -> 4 -> 6 -> 8 -> 9 -> 10 -> 11 -> 2 -> 12
        class TestModel(models.Model):
            class Meta:
                app_label = "vert_core"

        class TestForm(StyledModelForm):
            checkbox = forms.BooleanField(required=False)
            textarea = forms.CharField(widget=forms.Textarea())
            date = forms.DateField(widget=forms.DateInput())

            class Meta:
                model = TestModel
                fields = ("checkbox", "textarea", "date")

        form = TestForm()

        self.assertEqual(list(form.fields), ["checkbox", "textarea", "date"])
        self.assertEqual(form.fields["checkbox"].widget.attrs["class"], "form-checkbox")
        self.assertEqual(
            form.fields["textarea"].widget.attrs["class"], "form-input form-input--textarea"
        )
        self.assertEqual(form.fields["date"].widget.attrs["class"], "form-input")
        self.assertEqual(form.fields["date"].widget.attrs["type"], "date")
