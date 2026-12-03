from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin

from .models import Clinic, Owner, Profile


class ProfileInline(admin.StackedInline):
    model = Profile
    fk_name = "user"
    can_delete = False
    fields = ("role", "clinic", "approved_at", "approved_by")
    readonly_fields = ("approved_by",)

    def has_add_permission(self, request, obj):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser


class AccountAdmin(UserAdmin):
    inlines = (ProfileInline,)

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


class RecordAdmin(admin.ModelAdmin):
    readonly_fields = ("created_by", "created_at", "updated_by", "updated_at")

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if not change:
            obj.created_by = request.user
        obj.updated_by = request.user
        super().save_model(request, obj, form, change)


@admin.register(Clinic)
class ClinicAdmin(RecordAdmin):
    search_fields = ("name",)


@admin.register(Owner)
class OwnerAdmin(RecordAdmin):
    list_display = ("first_name", "last_name", "clinic", "user", "archived_at")
    search_fields = ("first_name", "last_name", "user__username")
    autocomplete_fields = ("user", "clinic")


admin.site.unregister(get_user_model())
admin.site.register(get_user_model(), AccountAdmin)
