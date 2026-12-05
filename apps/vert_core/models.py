from datetime import date

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Lower

E164 = r"^\+[1-9][0-9]{7,14}$"

class Audited(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.PROTECT, related_name="+", db_index=False)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.PROTECT, related_name="+", db_index=False)

    class Meta:
        abstract = True

class Archivable(models.Model):
    archived_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        abstract = True

class User(models.Model):
    """Legacy placeholder record, retained for data review."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    user_name = models.CharField(max_length=100, default="No Name")
    first_name = models.CharField(max_length=100, blank=True)   # TODO: implement into views and templates
    last_name = models.CharField(max_length=100, blank=True)    # TODO: implement into views and templates
    title = models.CharField(max_length=100, blank=True)        # TODO: implement into views and templates (e.g. "Dr.", "Mr.", "Ms.")
    email = models.EmailField(blank=True)                       # TODO: implement into views and templates
    phone = models.CharField(max_length=30, blank=True)         # TODO: implement into views and templates
    additional_notes = models.TextField()
    pet_image = models.ImageField(upload_to="pets", default="pets/default.png")

    def __str__(self):
        return self.user.username if self.user else "No User"

class PetOwner(models.Model):
    """Legacy contact information, retained for data review."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    home_address = models.TextField(blank=True)
    emergency_contact_name = models.CharField(max_length=150, blank=True)
    emergency_contact_phone = models.CharField(max_length=30, blank=True)

    @property
    def full_name(self) -> str:
        return self.user.get_full_name() if self.user_id else ""

    def __str__(self) -> str:
        return self.full_name or "Owner"

class Clinic(Audited, Archivable):
    name = models.CharField(max_length=150)
    address = models.TextField(blank=True, default="", db_default="")
    phone = models.CharField(max_length=20, blank=True, default="", db_default="")

    class Meta:
        db_table = "vert_core_clinic"
        constraints = [
            models.CheckConstraint(condition=Q(name__regex=r"\S"), name="ck_clinic_name_not_blank"),
            models.UniqueConstraint(Lower("name"), name="uq_clinic_name_lower"),
            models.CheckConstraint(condition=Q(phone="") | Q(phone__regex=E164), name="ck_clinic_phone_e164"),
        ]

    def __str__(self) -> str:
        return self.name

class ProfileRole(models.TextChoices):
    ADMIN = "admin", "Admin"
    VETERINARIAN = "veterinarian", "Veterinarian"
    CLINIC_STAFF = "clinic_staff", "Clinic staff"
    PET_OWNER = "pet_owner", "Pet owner"

class Profile(Audited):
    Role = ProfileRole
    # one per sign-in account, blank role means account sees nothing
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=Role.choices, blank=True, default="", db_default="")
    clinic = models.ForeignKey(Clinic, null=True, blank=True, on_delete=models.PROTECT)
    requested_clinic = models.CharField(max_length=150, blank=True, default="", db_default="")
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.PROTECT, related_name="+", db_index=False)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(role__in=ProfileRole.values) | Q(role=""), name="ck_profile_role"),
            models.CheckConstraint(condition=Q(approved_by__isnull=True) | Q(approved_at__isnull=False), name="ck_profile_approver_needs_time"),
        ]

    def __str__(self):
        return f"{self.user} ({self.get_role_display() or 'no role'})"

class Owner(Audited, Archivable):
    # Records without a verified clinic are visible only to administrators and their linked owner.
    clinic = models.ForeignKey(Clinic, null=True, blank=True, on_delete=models.PROTECT, related_name="owners")
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="owner_record")
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    phone = models.CharField(max_length=20, blank=True, default="", db_default="")
    email = models.EmailField(max_length=254, blank=True, default="", db_default="")
    address = models.TextField(blank=True, default="", db_default="")
    emergency_contact_name = models.CharField(max_length=150, blank=True, default="", db_default="")
    emergency_contact_phone = models.CharField(max_length=20, blank=True, default="", db_default="")
    notes = models.TextField(blank=True, default="", db_default="")

    class Meta:
        db_table = "vert_core_owner"
        constraints = [
            models.CheckConstraint(condition=Q(first_name__regex=r"\S"), name="ck_owner_first_name_not_blank"),
            models.CheckConstraint(condition=Q(last_name__regex=r"\S"), name="ck_owner_last_name_not_blank"),
            models.CheckConstraint(condition=Q(phone="") | Q(phone__regex=E164), name="ck_owner_phone_e164"),
            models.CheckConstraint(condition=Q(email=Lower("email")), name="ck_owner_email_lower"),
            models.CheckConstraint(condition=Q(emergency_contact_phone="") | Q(emergency_contact_phone__regex=E164), name="ck_owner_emergency_phone_e164"),
        ]
        indexes = [models.Index(fields=["phone"], name="ix_owner_phone")]

    def __str__(self) -> str:
        return f"{self.first_name} {self.last_name}"

# Module level so Pet.Meta below can read their values.
class PetSpecies(models.TextChoices):
    DOG = "dog", "Dog"
    CAT = "cat", "Cat"
    RABBIT = "rabbit", "Rabbit"
    BIRD = "bird", "Bird"
    REPTILE = "reptile", "Reptile"
    SMALL_MAMMAL = "small_mammal", "Small mammal"
    OTHER = "other", "Other"

class PetSex(models.TextChoices):
    MALE = "male", "Male"
    FEMALE = "female", "Female"
    UNKNOWN = "unknown", "Unknown"

class ReproductiveStatus(models.TextChoices):
    INTACT = "intact", "Intact"
    NEUTERED = "neutered", "Neutered"
    SPAYED = "spayed", "Spayed"
    UNKNOWN = "unknown", "Unknown"

    @classmethod
    def for_sex(cls, sex):
        if sex == PetSex.MALE:
            return cls.INTACT, cls.NEUTERED, cls.UNKNOWN
        if sex == PetSex.FEMALE:
            return cls.INTACT, cls.SPAYED, cls.UNKNOWN
        return cls.INTACT, cls.UNKNOWN

class MicrochipStatus(models.TextChoices):
    YES = "yes", "Yes"
    NO = "no", "No"
    UNKNOWN = "unknown", "Unknown"

class HealthState(models.TextChoices):
    # Jake's form values: unknown and none stay distinct
    UNKNOWN = "unknown", "Unknown"
    ABSENT = "absent", "Absent"
    RECORDED = "recorded", "Recorded"

class Pet(Audited, Archivable):
    Species = PetSpecies
    Sex = PetSex
    Reproductive = ReproductiveStatus
    Microchip = MicrochipStatus
    State = HealthState
    clinic = models.ForeignKey(Clinic, null=True, blank=True, on_delete=models.PROTECT, related_name="pets")
    name = models.CharField(max_length=100)
    species = models.CharField(max_length=20, choices=PetSpecies.choices)
    breed = models.CharField(max_length=100, blank=True, default="", db_default="")
    sex = models.CharField(max_length=10, choices=PetSex.choices, default="unknown", db_default="unknown")
    reproductive_status = models.CharField(max_length=10, choices=ReproductiveStatus.choices, default="unknown", db_default="unknown")
    date_of_birth = models.DateField(null=True, blank=True)
    age = models.CharField(max_length=100, blank=True, default="", db_default="")
    adopted = models.BooleanField(null=True, blank=True)
    is_birth_date_estimated = models.BooleanField(default=False, db_default=False)
    weight_lbs = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    color_markings = models.CharField(max_length=150, blank=True, default="", db_default="")
    microchip_status = models.CharField(max_length=10, choices=MicrochipStatus.choices, default="unknown", db_default="unknown")
    microchip_id = models.CharField(max_length=15, null=True, blank=True, default=None)
    photo = models.CharField(max_length=100, blank=True, default="", db_default="")  # a path only; no uploads yet
    notes = models.TextField(blank=True, default="", db_default="")
    allergies_state = models.CharField(max_length=10, choices=HealthState.choices, default="unknown", db_default="unknown")
    chronic_conditions_state = models.CharField(max_length=10, choices=HealthState.choices, default="unknown", db_default="unknown")
    procedures_state = models.CharField(max_length=10, choices=HealthState.choices, default="unknown", db_default="unknown")
    procedures = models.TextField(blank=True, default="", db_default="")

    class Meta:
        db_table = "vert_core_pet"
        constraints = [
            models.CheckConstraint(condition=Q(name__regex=r"\S"), name="ck_pet_name_not_blank"),
            models.CheckConstraint(condition=Q(species__in=PetSpecies.values), name="ck_pet_species"),
            models.CheckConstraint(condition=Q(sex__in=PetSex.values), name="ck_pet_sex"),
            models.CheckConstraint(condition=Q(reproductive_status__in=ReproductiveStatus.values), name="ck_pet_reproductive_status"),
            models.CheckConstraint(condition=Q(microchip_status__in=MicrochipStatus.values), name="ck_pet_microchip_status"),
            models.CheckConstraint(condition=Q(microchip_id__isnull=True) | Q(microchip_status="yes"), name="ck_pet_microchip_id_requires_yes"),
            models.CheckConstraint(condition=Q(microchip_id__isnull=True) | Q(microchip_id__regex=r"^[0-9A-Z]{9,15}$"), name="ck_pet_microchip_id_format"),
            models.UniqueConstraint(fields=["microchip_id"], name="uq_pet_microchip_id"),
            models.CheckConstraint(condition=Q(weight_lbs__isnull=True) | Q(weight_lbs__gt=0, weight_lbs__lt=1000), name="ck_pet_weight_range"),
            models.CheckConstraint(condition=Q(date_of_birth__isnull=True) | Q(date_of_birth__gte=date(1900, 1, 1)), name="ck_pet_birth_date_floor"),
            models.CheckConstraint(condition=Q(allergies_state__in=HealthState.values), name="ck_pet_allergies_state"),
            models.CheckConstraint(condition=Q(chronic_conditions_state__in=HealthState.values), name="ck_pet_chronic_conditions_state"),
            models.CheckConstraint(condition=Q(procedures_state__in=HealthState.values), name="ck_pet_procedures_state"),
        ]

    def clean(self):
        super().clean()
        if self.reproductive_status in self.Reproductive.for_sex(self.sex):
            return
        # Earlier versions accepted sex and reproductive status independently.
        # Preserve an unchanged historical pair when another field is edited.
        if not self._state.adding and type(self).objects.using(self._state.db).filter(
            pk=self.pk, sex=self.sex, reproductive_status=self.reproductive_status,
        ).exists():
            return
        raise ValidationError({"reproductive_status": "Select a reproductive status that matches the pet's sex."})

    def __str__(self) -> str:
        return self.name

class PetOwnership(Audited, Archivable):
    # One row per pet-owner pair
    pet = models.ForeignKey(Pet, on_delete=models.PROTECT, related_name="ownerships", db_index=False)  # uq_pet_ownership_pet_owner already starts with pet_id
    owner = models.ForeignKey(Owner, on_delete=models.PROTECT, related_name="ownerships")
    is_primary = models.BooleanField(default=False, db_default=False)

    class Meta:
        db_table = "vert_core_pet_ownership"
        constraints = [
            models.UniqueConstraint(fields=["pet", "owner"], name="uq_pet_ownership_pet_owner"),
            models.UniqueConstraint(
                fields=["pet"], condition=Q(is_primary=True, archived_at__isnull=True),
                name="uq_pet_active_primary_owner",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.owner} - {self.pet}{' (primary)' if self.is_primary else ''}"

# Module level so the Meta classes below can read their values.
class HealthCategory(models.TextChoices):
    ALLERGY = "allergy", "Allergy"
    CHRONIC_CONDITION = "chronic_condition", "Chronic condition"

class VisitEntryType(models.TextChoices):
    VISIT = "visit", "Visit"
    CHECKUP = "checkup", "Checkup"
    PROCEDURE = "procedure", "Procedure"

class VisitStatus(models.TextChoices):
    SCHEDULED = "scheduled", "Scheduled"
    CHECKED_IN = "checked_in", "Checked in"
    IN_PROGRESS = "in_progress", "In progress"
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"

class MedicationStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    INACTIVE = "inactive", "Inactive"

class ClinicalAttention(models.TextChoices):
    HIGH_ATTENTION = "HIGH_ATTENTION", "High clinical attention"
    ADDITIONAL_REVIEW = "ADDITIONAL_REVIEW", "Additional review"
    ROUTINE = "ROUTINE", "Routine"
    NOT_REVIEWED = "NOT_REVIEWED", "Not reviewed"


class HealthEntry(Audited, Archivable):
    # One allergy or chronic condition
    Category = HealthCategory
    pet = models.ForeignKey(Pet, on_delete=models.PROTECT, related_name="health_entries", db_index=False)  # uq_health_entry_pet_category_name already starts with pet_id
    category = models.CharField(max_length=20, choices=HealthCategory.choices)
    name = models.CharField(max_length=150)

    class Meta:
        db_table = "vert_core_health_entry"
        constraints = [
            models.CheckConstraint(condition=Q(category__in=HealthCategory.values), name="ck_health_entry_category"),
            models.CheckConstraint(condition=Q(name__regex=r"\S"), name="ck_health_entry_name_not_blank"),
            models.UniqueConstraint("pet", "category", Lower("name"), condition=Q(archived_at__isnull=True), name="uq_health_entry_pet_category_name"),
        ]

    def __str__(self) -> str:
        return f"{self.get_category_display()}: {self.name}"

class Visit(Audited, Archivable):
    EntryType = VisitEntryType
    Status = VisitStatus
    # The two composite indexes below start with pet_id and clinic_id; no query uses the other two.
    pet = models.ForeignKey(Pet, on_delete=models.PROTECT, related_name="visits", db_index=False)
    clinic = models.ForeignKey(Clinic, on_delete=models.PROTECT, related_name="visits", db_index=False)
    clinician = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="clinician_visits", db_index=False)
    brought_in_by = models.ForeignKey(Owner, null=True, blank=True, on_delete=models.PROTECT, related_name="visits_brought_in", db_index=False)
    entry_type = models.CharField(max_length=20, choices=VisitEntryType.choices, default="visit", db_default="visit")
    status = models.CharField(max_length=20, choices=VisitStatus.choices, default="scheduled", db_default="scheduled")
    occurred_at = models.DateTimeField()
    reason = models.CharField(max_length=200)
    result = models.CharField(max_length=500, blank=True, default="", db_default="")
    pre_visit_notes = models.TextField(blank=True, default="", db_default="")
    presenting_concern = models.TextField(blank=True, default="", db_default="")
    examination_findings = models.TextField(blank=True, default="", db_default="")
    diagnostic_results = models.TextField(blank=True, default="", db_default="")
    assessment = models.TextField(blank=True, default="", db_default="")
    treatment = models.TextField(blank=True, default="", db_default="")
    follow_up = models.TextField(blank=True, default="", db_default="")
    notes = models.TextField(blank=True, default="", db_default="")

    class Meta:
        db_table = "vert_core_visit"
        constraints = [
            models.CheckConstraint(condition=Q(entry_type__in=VisitEntryType.values), name="ck_visit_entry_type"),
            models.CheckConstraint(condition=Q(status__in=VisitStatus.values), name="ck_visit_status"),
            models.CheckConstraint(condition=Q(reason__regex=r"\S"), name="ck_visit_reason_not_blank"),
        ]
        indexes = [
            models.Index(fields=["pet", "-occurred_at"], name="ix_visit_pet_occurred"),
            models.Index(fields=["clinic", "occurred_at"], name="ix_visit_clinic_occurred"),
        ]

    def __str__(self) -> str:
        return f"{self.reason} ({self.occurred_at:%Y-%m-%d})"

class Medication(Audited, Archivable):
    Status = MedicationStatus
    ClinicalAttention = ClinicalAttention
    pet = models.ForeignKey(Pet, on_delete=models.PROTECT, related_name="medications")
    visit = models.ForeignKey(Visit, null=True, blank=True, on_delete=models.PROTECT, related_name="medications")
    name = models.CharField(max_length=150)
    directions = models.TextField()
    status = models.CharField(max_length=20, choices=MedicationStatus.choices, default="active", db_default="active")
    started_on = models.DateField(null=True, blank=True)
    ended_on = models.DateField(null=True, blank=True)
    catalog_source = models.CharField(max_length=32, blank=True, default="", db_default="")
    catalog_reference = models.CharField(max_length=255, blank=True, default="", db_default="")
    active_ingredient = models.CharField(max_length=255, blank=True, default="", db_default="")
    fda_application_number = models.CharField(max_length=50, blank=True, default="", db_default="")
    clinical_attention = models.CharField(
        max_length=30, choices=ClinicalAttention.choices,
        default=ClinicalAttention.NOT_REVIEWED, db_default=ClinicalAttention.NOT_REVIEWED,
    )

    class Meta:
        db_table = "vert_core_medication"
        constraints = [
            models.CheckConstraint(condition=Q(status__in=MedicationStatus.values), name="ck_medication_status"),
            models.CheckConstraint(condition=Q(clinical_attention__in=ClinicalAttention.values), name="ck_medication_attention"),
            models.CheckConstraint(condition=Q(name__regex=r"\S"), name="ck_medication_name_not_blank"),
            models.CheckConstraint(condition=Q(directions__regex=r"\S"), name="ck_medication_directions_not_blank"),
            models.CheckConstraint(condition=Q(started_on__isnull=True) | Q(ended_on__isnull=True) | Q(ended_on__gte=F("started_on")), name="ck_medication_dates_order"),
        ]

    def __str__(self) -> str:
        return self.name
