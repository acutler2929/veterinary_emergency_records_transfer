import re

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import models
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from .models import (
    E164, HealthCategory, HealthEntry, HealthState, Pet, PetOwnership, Profile,
)
from .record_payloads import pet_findings


class RecordError(Exception):
    def __init__(self, message, status=400, errors=None):
        super().__init__(message)
        self.status = status
        self.errors = errors


def field_error(name, message):
    raise RecordError("Check the highlighted fields.", errors={name: [message]})


def require_fields(data, fields):
    errors = {name: ["This field is required."] for name in fields if name not in data}
    if errors:
        raise RecordError("Check the highlighted fields.", errors=errors)


def integer_identifier(value, name):
    if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) <= 19:
        value = int(value)
    if type(value) is not int or not 0 < value < 2**63:
        field_error(name, "Select a valid record.")
    return value


def lock_record(queryset, identifier):
    return queryset.model.objects.select_for_update().filter(
        pk=identifier, pk__in=queryset.filter(pk=identifier).values("pk"),
    ).first()


def relationship(data, name, queryset, *, optional=False, lock=False):
    value = data.get(name)
    if optional and value in (None, ""):
        return None
    identifier = integer_identifier(value, name)
    record = lock_record(queryset, identifier) if lock else queryset.filter(pk=identifier).first()
    if not record or getattr(record, "archived_at", None):
        field_error(name, "Select an available record.")
    return record


def clinicians(access):
    return get_user_model().objects.filter(
        is_active=True,
        profile__role=Profile.Role.VETERINARIAN,
        profile__approved_at__lte=timezone.now(),
        profile__clinic_id__in=access.clinics().values("pk"),
    )


def check_request_fields(data, fields):
    unexpected = data.keys() - set(fields) - {"updated_at"}
    if unexpected:
        raise RecordError("The request contains fields this resource does not accept.")


def check_version(record, data):
    if "updated_at" not in data:
        return
    current = record.updated_at
    submitted = data["updated_at"]
    parsed = None
    try:
        if isinstance(submitted, str):
            parsed = parse_datetime(submitted)
    except ValueError:
        pass
    if not parsed or timezone.is_naive(parsed):
        field_error("updated_at", "Send a timestamp with a time zone.")
    if current and parsed != current:
        raise RecordError("This record has changed. Refresh it before saving again.", status=409)


def assign_fields(record, data, fields, *, allow_null_defaults=()):
    for name in fields:
        if name not in data:
            continue
        value = data[name]
        field = record._meta.get_field(name)
        if isinstance(field, (models.CharField, models.TextField)):
            value = text_value(value, name)
        elif isinstance(field, models.BooleanField):
            if type(value) is not bool and not (value is None and field.null):
                field_error(name, "Choose a boolean value.")
        elif isinstance(field, models.DateField):
            if value in (None, "") and field.null:
                value = None
            else:
                try:
                    value = None if type(value) is not str else (
                        parse_datetime(value) if isinstance(field, models.DateTimeField) else parse_date(value)
                    )
                except ValueError:
                    value = None
                if not value:
                    field_error(name, "Enter a valid date or time.")
                if isinstance(field, models.DateTimeField) and timezone.is_naive(value):
                    field_error(name, "Include a time zone with the visit time.")
        elif isinstance(field, models.DecimalField):
            if value in (None, "") and field.null:
                value = None
            elif type(value) not in (str, float, int):
                field_error(name, "Enter a valid number.")
        if name in allow_null_defaults and value == "":
            value = field.get_default()
        setattr(record, name, value)


def text_value(value, name):
    if value is None:
        return ""
    if not isinstance(value, str) or "\x00" in value:
        field_error(name, "Enter valid text.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        field_error(name, "Enter valid text.")
    return value.strip()


def phone_number(value, name):
    # Accept common US punctuation and explicitly prefixed international numbers.
    number = re.sub(r"[ ().-]", "", value)
    if re.fullmatch(r"[0-9]{10}", number):
        number = "+1" + number
    if re.fullmatch(r"1[0-9]{10}", number):
        number = "+" + number
    if number and not re.fullmatch(E164, number):
        field_error(name, "Enter a 10-digit US phone number or include the international country code.")
    return number


def save_record(record, user):
    if record.pk is None:
        record.created_by = user
    record.updated_by = user
    record.full_clean()
    record.save()


def clinic_for_new_record(data, access, from_owner=None):
    if "clinic_id" in data and data["clinic_id"] not in (None, ""):
        return relationship(data, "clinic_id", access.clinics())
    if access.clinic_id:
        return access.clinics().get(pk=access.clinic_id)
    if from_owner and from_owner.clinic_id:
        return relationship({"clinic_id": from_owner.clinic_id}, "clinic_id", access.clinics())
    choices = list(access.clinics().order_by("pk")[:2])
    if len(choices) != 1:
        field_error("clinic_id", "Select the clinic responsible for this record.")
    return choices[0]


def check_fixed_relationship(record, data, name):
    submitted = data.get(name)
    if submitted in (None, "") and getattr(record, name) is None:
        return
    if name in data and integer_identifier(submitted, name) != getattr(record, name):
        field_error(name, "This record's association cannot be changed.")


def save_owner(owner, data, access, user):
    fields = ("first_name", "last_name", "email", "phone", "address", "emergency_contact_name", "emergency_contact_phone", "notes")
    check_request_fields(data, (*fields, "clinic_id"))
    assign_fields(owner, data, fields)
    if owner.pk:
        check_fixed_relationship(owner, data, "clinic_id")
    else:
        owner.clinic = clinic_for_new_record(data, access)
    owner.email = owner.email.lower()
    if owner.email:
        try:
            validate_email(owner.email)
        except ValidationError:
            field_error("email", "Enter a valid email address.")
    owner.phone = phone_number(owner.phone, "phone")
    owner.emergency_contact_phone = phone_number(owner.emergency_contact_phone, "emergency_contact_phone")
    save_record(owner, user)


def save_clinic(clinic, data, access, user):
    fields = ("name", "address", "phone")
    check_request_fields(data, fields)
    assign_fields(clinic, data, fields)
    clinic.phone = phone_number(clinic.phone, "phone")
    save_record(clinic, user)


def requested_findings(pet, changes):
    names = ("allergies", "chronic_conditions", "procedures")
    if not isinstance(changes, dict) or changes.keys() - set(names):
        field_error("critical", "Provide allergy, chronic condition, or procedure findings.")
    existing = pet_findings(pet) if pet.pk else {}
    result = {}
    for name, supplied in changes.items():
        if not isinstance(supplied, dict) or supplied.keys() - {"state", "text"}:
            field_error(name, "Provide a recording state and finding text.")
        current = existing.get(name, {})
        state = supplied.get("state", current.get("state", HealthState.UNKNOWN))
        if state not in HealthState.values:
            field_error(f"{name}_state", "Select a recording state.")
        value = text_value(supplied.get("text", current.get("text") if state == HealthState.RECORDED else None), name)
        if state == HealthState.RECORDED and not value:
            field_error(name, "Describe the recorded finding.")
        if state != HealthState.RECORDED and value:
            field_error(name, "Use the recorded state to save finding text.")
        if name != "procedures" and any(len(line.strip()) > 150 for line in value.splitlines()):
            field_error(name, "Enter one finding per line, up to 150 characters each.")
        result[name] = (state, value)
    return result


def update_health_entries(pet, category, text, user):
    active = {
        item.name.casefold(): item
        for item in HealthEntry.objects.filter(pet=pet, category=category, archived_at__isnull=True)
    }
    names = {line.strip().casefold(): line.strip() for line in text.splitlines() if line.strip()}
    for key, name in names.items():
        item = active.pop(key, None)
        if item is None:
            HealthEntry.objects.create(pet=pet, category=category, name=name, created_by=user, updated_by=user)
        elif item.name != name:
            item.name = name
            item.updated_by = user
            item.save(update_fields=["name", "updated_by", "updated_at"])
    now = timezone.now()
    HealthEntry.objects.filter(pk__in=[item.pk for item in active.values()]).update(
        archived_at=now, updated_by=user, updated_at=now,
    )


def update_primary_owner(pet, owner, user):
    current = PetOwnership.objects.filter(pet=pet, is_primary=True, archived_at__isnull=True).first()
    if current and current.owner_id == owner.pk:
        return
    if current:
        archive_record(current, user)
    ownership, created = PetOwnership.objects.get_or_create(
        pet=pet, owner=owner, defaults={"is_primary": True, "created_by": user, "updated_by": user},
    )
    if not created:
        ownership.is_primary = True
        ownership.archived_at = None
        ownership.updated_by = user
        ownership.save(update_fields=["is_primary", "archived_at", "updated_by", "updated_at"])


def save_pet(pet, data, access, user):
    fields = (
        "name", "species", "adopted", "breed", "date_of_birth", "age", "is_birth_date_estimated",
        "weight_lbs", "sex", "reproductive_status", "color_markings", "microchip_status", "microchip_id", "notes",
    )
    check_request_fields(data, (*fields, "clinic_id", "owner_id", "critical", "photo"))
    if data.get("photo") is not None:
        field_error("photo", "Pet photograph uploads are unavailable.")
    assign_fields(pet, data, fields, allow_null_defaults=("sex", "reproductive_status", "microchip_status"))
    owner = None
    if pet.pk is None or "owner_id" in data:
        owner = relationship(data, "owner_id", access.owners(), lock=True)
    if pet.pk:
        check_fixed_relationship(pet, data, "clinic_id")
    else:
        pet.clinic = clinic_for_new_record(data, access, from_owner=owner)
    if owner and owner.clinic_id != pet.clinic_id:
        field_error("owner_id", "Choose an owner from the same clinic as the pet.")
    if pet.date_of_birth and pet.date_of_birth > timezone.localdate():
        field_error("date_of_birth", "Date of birth cannot be in the future.")
    if pet.is_birth_date_estimated and not pet.date_of_birth:
        if "is_birth_date_estimated" in data:
            field_error("is_birth_date_estimated", "Enter the estimated date of birth.")
        pet.is_birth_date_estimated = False
    if pet.species != Pet.Species.DOG:
        pet.adopted = None
    pet.microchip_id = pet.microchip_id.upper() if pet.microchip_id else None
    if pet.microchip_id:
        if not re.fullmatch(r"[0-9A-Z]{9,15}", pet.microchip_id):
            field_error("microchip_id", "Enter a microchip ID with 9 to 15 letters or numbers.")
        if data.get("microchip_status") not in (None, "", Pet.Microchip.YES):
            field_error("microchip_status", "Select Yes for a recorded microchip ID.")
        pet.microchip_status = Pet.Microchip.YES
    findings = requested_findings(pet, data["critical"]) if "critical" in data else {}
    for name, (state, value) in findings.items():
        setattr(pet, f"{name}_state", state)
        if name == "procedures":
            pet.procedures = value
    save_record(pet, user)
    if owner:
        update_primary_owner(pet, owner, user)
    for name, category in (("allergies", HealthCategory.ALLERGY), ("chronic_conditions", HealthCategory.CHRONIC_CONDITION)):
        if name in findings:
            update_health_entries(pet, category, findings[name][1], user)


def save_visit(visit, data, access, user):
    fields = (
        "entry_type", "occurred_at", "status", "reason", "result", "pre_visit_notes",
        "presenting_concern", "examination_findings", "diagnostic_results", "assessment",
        "treatment", "follow_up", "notes",
    )
    check_request_fields(data, (*fields, "pet_id", "clinic_id", "clinician_id", "brought_in_by_id"))
    if visit.pk:
        check_fixed_relationship(visit, data, "pet_id")
        check_fixed_relationship(visit, data, "clinic_id")
    else:
        require_fields(data, ("pet_id", "clinic_id", "occurred_at"))
        visit.pet = relationship(data, "pet_id", access.pets(), lock=True)
        visit.clinic = relationship(data, "clinic_id", access.clinics())
        if visit.pet.clinic_id != visit.clinic_id:
            field_error("clinic_id", "Choose the clinic responsible for this pet.")
    if "clinician_id" in data:
        visit.clinician = relationship(
            data, "clinician_id", clinicians(access).filter(profile__clinic_id=visit.clinic_id), optional=True,
        )
    if "brought_in_by_id" in data:
        visit.brought_in_by = relationship(data, "brought_in_by_id", access.owners().filter(
            ownerships__pet_id=visit.pet_id, ownerships__archived_at__isnull=True,
        ), optional=True)
    assign_fields(visit, data, fields)
    if not visit.reason and "reason" not in data and visit.presenting_concern:
        visit.reason = visit.presenting_concern[:200]
    save_record(visit, user)


def save_medication(medication, data, access, user):
    fields = ("name", "directions", "status", "started_on", "ended_on")
    check_request_fields(data, (*fields, "pet_id", "visit_id", "catalog_id"))
    original_name = medication.name
    original_reference = medication.catalog_reference
    if medication.pk:
        check_fixed_relationship(medication, data, "pet_id")
    else:
        medication.pet = relationship(data, "pet_id", access.pets(), lock=True)
    if "visit_id" in data:
        medication.visit = relationship(
            data, "visit_id", access.visits().filter(pet_id=medication.pet_id), optional=True, lock=True,
        )
    assign_fields(medication, data, fields)
    catalog_id = data.get("catalog_id")
    if catalog_id not in (None, ""):
        from apps.medication_catalog.views import resolve_selection

        try:
            selection = resolve_selection(catalog_id)
        except ValueError:
            field_error("name", "Search for and select the medication again.")
        for key in ("name", "active_ingredient", "fda_application_number", "catalog_source", "catalog_reference"):
            setattr(medication, key, selection[key])
    elif original_name != medication.name:
        medication.active_ingredient = ""
        medication.fda_application_number = ""
        medication.catalog_source = ""
        medication.catalog_reference = ""
    if (original_name, original_reference) != (medication.name, medication.catalog_reference):
        medication.clinical_attention = medication._meta.get_field("clinical_attention").get_default()
    if medication.started_on and medication.ended_on and medication.ended_on < medication.started_on:
        field_error("ended_on", "The end date cannot precede the start date.")
    save_record(medication, user)


def archive_record(record, user):
    record.archived_at = timezone.now()
    record.updated_by = user
    record.save(update_fields=["archived_at", "updated_by", "updated_at"])
