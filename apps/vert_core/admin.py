from django import forms
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm
from django.core.exceptions import ValidationError

from .models import Clinic, HealthEntry, Medication, Owner, Pet, PetOwnership, Profile, Visit
from .normalize import normalize_email, normalize_phone


class SuperuserRecordAdmin(admin.ModelAdmin):
    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False


class AuditedAdmin(SuperuserRecordAdmin):
    readonly_fields = ("created_by", "created_at", "updated_by", "updated_at")

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(Clinic)
class ClinicAdmin(AuditedAdmin):
    search_fields = ("name",)


class OwnerForm(forms.ModelForm):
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
    list_display = ("first_name", "last_name", "clinic", "user", "archived_at")
    search_fields = ("first_name", "last_name", "user__username")
    autocomplete_fields = ("user", "clinic")


@admin.register(Pet, PetOwnership)
class ViewOnlyAdmin(SuperuserRecordAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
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


class ProfileApprovalForm(forms.ModelForm):
    def clean(self):
        data = super().clean()
        first_approval = (
            self.instance.requested_clinic and not self.instance.approved_at and data.get("approved_at")
        )
        if first_approval:
            if data.get("role") not in (Profile.Role.VETERINARIAN, Profile.Role.CLINIC_STAFF):
                self.add_error("role", "Choose a provider role to approve this registration.")
            clinic = data.get("clinic")
            if not clinic or clinic.archived_at:
                self.add_error("clinic", "Assign an active clinic after verifying the requested affiliation.")
        return data


class PendingProviderFilter(admin.SimpleListFilter):
    title = "provider enrollment"
    parameter_name = "provider_enrollment"

    def lookups(self, request, model_admin):
        return [("pending", "Pending review")]

    def queryset(self, request, queryset):
        if self.value() == "pending":
            return queryset.filter(profile__approved_at__isnull=True, profile__requested_clinic__gt="")
        return queryset


class ProfileInline(admin.StackedInline):
    model = Profile
    form = ProfileApprovalForm
    fk_name = "user"
    can_delete = False
    fields = ("requested_clinic", "role", "clinic", "approved_at", "approved_by")
    readonly_fields = ("requested_clinic", "approved_by")

    def has_add_permission(self, request, obj):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser


class AccountChangeForm(UserChangeForm):
    def clean_email(self):
        email = normalize_email(self.cleaned_data.get("email"))
        others = get_user_model().objects.exclude(pk=self.instance.pk)
        if email and others.filter(email__iexact=email).exists():
            raise ValidationError("Another account already uses this email.")
        return email


class AccountAdmin(UserAdmin):
    form = AccountChangeForm
    inlines = (ProfileInline,)

    def get_list_filter(self, request):
        filters = super().get_list_filter(request)
        return (*filters, PendingProviderFilter) if request.user.is_superuser else filters

    def get_inlines(self, request, obj):
        return self.inlines if obj else ()

    def save_formset(self, request, form, formset, change):
        profiles = formset.save(commit=False)
        approvals_changed = {
            profile.pk for profile, fields in formset.changed_objects if "approved_at" in fields
        }
        for profile in profiles:
            if not profile.created_by_id:
                profile.created_by = request.user
            profile.updated_by = request.user
            if not profile.approved_at:
                profile.approved_by = None
            elif not profile.approved_by_id or profile.pk in approvals_changed:
                profile.approved_by = request.user
            profile.save()
        formset.save_m2m()


admin.site.unregister(get_user_model())
admin.site.register(get_user_model(), AccountAdmin)
