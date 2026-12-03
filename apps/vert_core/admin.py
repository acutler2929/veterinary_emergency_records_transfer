from django import forms
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm
from django.core.exceptions import ValidationError
from .models import Clinic, HealthEntry, Medication, Owner, Pet, PetOwnership, Profile, User, Visit
from .normalize import normalize_email, normalize_phone
admin.site.register(User)

class AuditedAdmin(admin.ModelAdmin):
    # Who created and last changed a row comes from the signed-in account, never from the form.
    readonly_fields = ("created_by", "updated_by")
    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)

@admin.register(Clinic)
class ClinicAdmin(AuditedAdmin):
    # Clinics are archived, never deleted (ADR-0005).
    def has_delete_permission(self, request, obj=None):
        return False

class OwnerForm(forms.ModelForm):
    # Store phones in E.164 and emails in lower case; a bad phone is a form error, not a crash.
    class Meta:
        model = Owner
        fields = "__all__"

    def clean_phone(self):
        return normalize_phone(self.cleaned_data.get("phone"))

    def clean_emergency_contact_phone(self):
        return normalize_phone(self.cleaned_data.get("emergency_contact_phone"))

    def clean_email(self):
        return normalize_email(self.cleaned_data.get("email"))

@admin.register(Owner)
class OwnerAdmin(AuditedAdmin):
    form = OwnerForm
    # Owners are archived, never deleted.
    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(Pet, PetOwnership)
class ViewOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(HealthEntry)
class HealthEntryAdmin(ViewOnlyAdmin):
    list_display = ("pet", "category", "name", "archived_at")
    list_select_related = ("pet",)
    search_fields = ("name", "pet__name")

@admin.register(Visit)
class VisitAdmin(ViewOnlyAdmin):
    list_display = ("occurred_at", "pet", "clinic", "entry_type", "status", "reason", "clinician", "brought_in_by")
    list_select_related = ("pet", "clinic", "clinician", "brought_in_by")
    search_fields = ("reason", "pet__name", "clinic__name")

@admin.register(Medication)
class MedicationAdmin(ViewOnlyAdmin):
    list_display = ("name", "pet", "status", "started_on", "ended_on", "visit")
    list_select_related = ("pet", "visit")
    search_fields = ("name", "pet__name")

class ProfileInLine(admin.StackedInline):
    model = Profile
    fk_name = 'user'  # Profile has other links to accounts (approved_by, created_by, updated_by)
    can_delete = False
    fields = ['role', 'clinic', 'approved_at']

class AccountChangeForm(UserChangeForm):
    def clean_email(self):
        # Emails are unique ignoring case, show a form error instead of a database error.
        email = normalize_email(self.cleaned_data.get("email"))
        others = get_user_model().objects.exclude(pk=self.instance.pk)
        if email and others.filter(email__iexact=email).exists():
            raise ValidationError("Another account already uses this email.")
        return email

class AccountAdmin(UserAdmin):
    form = AccountChangeForm
    inlines = [ProfileInLine]

    def get_inlines(self, request, obj):
        return self.inlines if obj else[]

admin.site.unregister(get_user_model())
admin.site.register(get_user_model(), AccountAdmin)

# from django.contrib import admin

# from .models import Medication, Owner, Pet, Vaccine, Visit


# @admin.register(Owner)
# class OwnerAdmin(admin.ModelAdmin):
#     list_display = ("full_name", "email", "phone")
#     search_fields = ("first_name", "last_name", "email", "phone")


# @admin.register(Pet)
# class PetAdmin(admin.ModelAdmin):
#     list_display = ("name", "species", "breed", "owner", "weight_lbs", "updated_at")
#     list_filter = ("species", "sex", "spayed_neutered")
#     search_fields = ("name", "breed", "owner__first_name", "owner__last_name", "microchip_id")


# @admin.register(Visit)
# class VisitAdmin(admin.ModelAdmin):
#     list_display = ("pet", "visited_on", "visit_type", "clinic_name", "veterinarian", "follow_up_date")
#     list_filter = ("visit_type", "visited_on")
#     search_fields = ("pet__name", "clinic_name", "veterinarian")


# @admin.register(Vaccine)
# class VaccineAdmin(admin.ModelAdmin):
#     list_display = ("name", "pet", "date_administered", "next_due", "provider", "due_status")
#     list_filter = ("next_due",)
#     search_fields = ("name", "pet__name", "provider", "lot_number")


# @admin.register(Medication)
# class MedicationAdmin(admin.ModelAdmin):
#     list_display = ("name", "pet", "dosage", "frequency", "start_date", "end_date", "status_label")
#     list_filter = ("active", "start_date", "end_date")
#     search_fields = ("name", "pet__name", "prescribing_vet")
