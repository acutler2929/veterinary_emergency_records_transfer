from django.conf import settings
from django.db import models


class MedicationCatalog(models.Model):
    class ClinicalAttention(models.TextChoices):
        HIGH_ATTENTION = "HIGH_ATTENTION", "High Clinical Attention"
        ADDITIONAL_REVIEW = "ADDITIONAL_REVIEW", "Additional Review"
        ROUTINE = "ROUTINE", "Routine"
        NOT_REVIEWED = "NOT_REVIEWED", "Not Reviewed"

    name = models.CharField(max_length=255)
    # The importer builds this key from the FDA application number.
    source_key = models.CharField(max_length=32, unique=True)
    fda_application_number = models.CharField(max_length=7)
    active_ingredient = models.TextField(blank=True)
    available_in_catalog = models.BooleanField(default=True)
    fda_withdrawn_on = models.DateField(null=True, blank=True)
    last_seen_at = models.DateTimeField(null=True, blank=True)

    # Keep historical labels while new entries default to Not Reviewed.
    clinical_attention = models.CharField(
        max_length=30,
        choices=ClinicalAttention.choices,
        default=ClinicalAttention.NOT_REVIEWED,
    )
    attention_changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    attention_changed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.name
