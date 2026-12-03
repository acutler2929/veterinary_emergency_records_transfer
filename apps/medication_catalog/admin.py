from django.contrib import admin

from .models import MedicationCatalog


@admin.register(MedicationCatalog)
class MedicationCatalogAdmin(admin.ModelAdmin):
    list_display = ("name", "fda_application_number", "clinical_attention", "available_in_catalog")
    list_filter = ("clinical_attention", "available_in_catalog")
    search_fields = ("name", "active_ingredient", "fda_application_number")
    ordering = ("name", "fda_application_number")
    # Existing labels remain visible while the team establishes a review policy.
    readonly_fields = (
        "name",
        "source_key",
        "fda_application_number",
        "active_ingredient",
        "available_in_catalog",
        "fda_withdrawn_on",
        "last_seen_at",
        "clinical_attention",
        "attention_changed_by",
        "attention_changed_at",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False
