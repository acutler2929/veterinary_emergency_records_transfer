"""Field names follow Jake's frontend/src/preview/sampleData.js and forms/fields.js."""
import calendar
import datetime
import re
from decimal import Decimal, InvalidOperation
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.models import Case, OuterRef, Prefetch, Q, Subquery, When
from django.db.models.functions import Coalesce, Greatest
from django.utils import timezone
from . import access
from .models import Clinic, HealthEntry, Medication, Owner, Pet, PetOwnership, Profile, Visit
from .normalize import normalize_phone

OPEN_STATUSES = ("scheduled", "checked_in", "in_progress")
RECENT_RECORD_LIMIT = 5
RECENT_RECORD_DAYS = 30
PROCEDURE_LIMIT = 5
AGE_PATTERN = re.compile(r"(\d+)\s+(year|month|week)s?", re.IGNORECASE)
# Keys a detail response returns. A form may send them back; they are ignored, never saved.
READ_ONLY_KEYS = {"id", "owner_name", "pet_name", "clinic_name", "clinician_name", "author", "updated_at", "active", "visits", "medications", "pets", "photo_url", "permissions", "can_add_visit", "can_change_photo", "age_label", "sex_label"}
DATE_PATTERN = re.compile(r"\d{4}-\d{2}-\d{2}")
BIGINT_MAX = 2 ** 63 - 1  # a larger id can't name a row, and PostgreSQL would refuse to compare it

#small helpers
def person(account):
    """An account's full name, or its username; None when there is no account."""
    if account is None:
        return None
    return account.get_full_name() or account.get_username()

def owner_name(owner):
    return f"{owner.first_name} {owner.last_name}"

def when(moment):
    """ISO 8601 with the offset of TIME_ZONE."""
    return timezone.localtime(moment).isoformat() if moment else None

def day(value):
    return value.isoformat() if value else None

def choices(text_choices):
    return [{"value": value, "label": label} for value, label in text_choices.choices]

def months_before(today, months):
    """The same day `months` months earlier; the 31st becomes the last day of a shorter month."""
    year, month = divmod(today.year * 12 + today.month - 1 - months, 12)
    month += 1
    return datetime.date(year, month, min(today.day, calendar.monthrange(year, month)[1]))

def birth_date_from_age(text, today):
    """'3 years', '5 months' or '2 weeks' (any case) back from today. Raises ValueError for anything else."""
    match = AGE_PATTERN.fullmatch(text.strip())
    if not match:
        raise ValueError(text)
    number, unit = int(match[1]), match[2].lower()
    try:
        if unit == "week":
            return today - datetime.timedelta(weeks=number)
        return months_before(today, number * 12 if unit == "year" else number)
    except (OverflowError, ValueError):  # too far back for a date
        raise ValueError(text) from None

def age_text(born, today):
    months = (today.year - born.year) * 12 + today.month - born.month - (today.day < born.day)
    if months >= 12:
        number, unit = months // 12, "year"
    elif months >= 1:
        number, unit = months, "month"
    else:
        number, unit = (today - born).days // 7, "week"
    return f"{number} {unit}{'' if number == 1 else 's'}"

def shown_age(pet):
    """The `age` a pet detail shows: text for an estimated birth date, otherwise None."""
    if pet.age:
        return pet.age
    if pet.is_birth_date_estimated and pet.date_of_birth:
        return age_text(pet.date_of_birth, timezone.localdate())
    return None

#querysets with what each shape needs, so no shape queries per row
def with_primary_owner(request, pets):
    primary = PetOwnership.objects.filter(
        archived_at__isnull=True, owner__in=access.records(request, Owner),
    ).select_related("owner").order_by("-is_primary", "pk")
    return pets.prefetch_related(Prefetch("ownerships", queryset=primary, to_attr="primary_links"))

def visit_rows(visits):
    return visits.select_related("pet", "clinic", "clinician", "created_by")

def pet_detail_rows(request, pets):
    return with_primary_owner(request, pets).prefetch_related(
        Prefetch("health_entries", queryset=HealthEntry.objects.filter(archived_at__isnull=True).order_by("pk"), to_attr="active_entries"),
        Prefetch("visits", queryset=visit_rows(access.records(request, Visit)).order_by("-occurred_at", "-pk"), to_attr="open_visits"),
        Prefetch("medications", queryset=access.records(request, Medication).order_by("-pk"), to_attr="open_medications"),
    )

#shapes
def audit_fields(request, record, resource):
    update = access.can_edit(request, record)
    return {
        "updated_at": when(record.updated_at),
        "permissions": {"update": update, "edit": update, "archive": access.can_archive(request, record)},
    }


def owner_item(owner):
    return {
        "id": owner.pk, "name": owner_name(owner), "first_name": owner.first_name, "last_name": owner.last_name,
        "email": owner.email, "phone": owner.phone, "clinic_id": owner.clinic_id,
    }

def owner_detail(request, owner):
    pets = with_primary_owner(request, access.records(request, Pet).filter(
        ownerships__owner=owner, ownerships__archived_at__isnull=True,
    ))
    data = owner_item(owner)
    data.update(
        **audit_fields(request, owner, "owners"),
        address=owner.address,
        emergency_contact_name=owner.emergency_contact_name,
        emergency_contact_phone=owner.emergency_contact_phone,
        notes=owner.notes,
        pets=[pet_item(pet) for pet in pets.order_by("name", "pk")],
    )
    return data

def photo_url(pet):
    """A checked address, not a public file link; the file name changes with every new photo (ADR-0048)."""
    return f"/api/frontend/pets/{pet.pk}/photo/?v={pet.photo.rsplit('/', 1)[-1][:8]}" if pet.photo else None

def age_label(pet):
    """The pet's age for lists, e.g. "4 years" or "About 2 years"; "" when nothing is recorded."""
    if pet.date_of_birth:
        age = age_text(pet.date_of_birth, timezone.localdate())
        return f"About {age}" if pet.is_birth_date_estimated else age
    return pet.age or ""

def pet_item(pet):
    link = pet.primary_links[0] if pet.primary_links else None
    owner = link.owner if link else None
    return {
        "id": pet.pk, "name": pet.name, "species": pet.species, "breed": pet.breed,
        "owner_id": owner.pk if owner else None,
        "owner_name": owner_name(owner) if owner else "",
        "owner_first_name": owner.first_name if owner else "",
        "owner_last_name": owner.last_name if owner else "",
        "owner_phone": owner.phone if owner else "",
        "microchip_id": pet.microchip_id, "species_label": pet.get_species_display(), "clinic_id": pet.clinic_id,
        "photo_url": photo_url(pet), "age_label": age_label(pet), "sex_label": pet.get_sex_display(),
    }

def procedures_text(visits):
    """The 5 newest procedure entries among `visits` (newest first), one per line. None if none."""
    lines = [f"{timezone.localtime(v.occurred_at).date().isoformat()} {v.reason}"
             for v in visits if v.entry_type == Visit.EntryType.PROCEDURE][:PROCEDURE_LIMIT]
    return "\n".join(lines) or None

def critical(pet):
    def finding(state, value):
        return {"state": state, "text": value if state == Pet.State.RECORDED else ""}

    def names(category):
        return "\n".join(e.name for e in pet.active_entries if e.category == category)

    past_visits = [
        row for row in pet.open_visits
        if row.occurred_at <= timezone.now() and row.status not in (Visit.Status.SCHEDULED, Visit.Status.CANCELLED)
    ]
    active = any(medication_is_active(m) for m in pet.open_medications)
    return {
        "allergies": finding(pet.allergies_state, names(HealthEntry.Category.ALLERGY)),
        "chronic_conditions": finding(pet.chronic_conditions_state, names(HealthEntry.Category.CHRONIC_CONDITION)),
        "procedures": finding(pet.procedures_state, pet.procedures or procedures_text(past_visits) or ""),
        "medications": finding(Pet.State.RECORDED if active else Pet.State.UNKNOWN, ""),
    }

def pet_detail(request, pet):
    """Needs a pet from pet_detail_rows."""
    data = pet_item(pet)
    data.update({
        **audit_fields(request, pet, "pets"),
        "can_add_visit": access.can_add_visit(request, pet),
        "date_of_birth": day(pet.date_of_birth),
        "is_birth_date_estimated": pet.is_birth_date_estimated,
        "age": shown_age(pet),
        "adopted": pet.adopted,
        "weight_lbs": str(pet.weight_lbs) if pet.weight_lbs is not None else None,
        "sex": pet.sex, "sex_label": pet.get_sex_display(),
        "reproductive_status": pet.reproductive_status, "reproductive_status_label": pet.get_reproductive_status_display(),
        "microchip_status": pet.microchip_status, "color_markings": pet.color_markings, "notes": pet.notes,
        "can_change_photo": access.can_change_photo(request, pet),
        "critical": critical(pet),
        "ownerships": [{"owner_id": link.owner_id, "is_primary": link.is_primary} for link in pet.primary_links],
        "visits": [visit_item(visit) for visit in pet.open_visits],
        "medications": [medication_detail(request, m) for m in pet.open_medications],
    })
    return data

def clinic_item(clinic):
    return {"id": clinic.pk, "name": clinic.name, "address": clinic.address, "phone": clinic.phone}

def clinic_detail(request, clinic):
    return {**clinic_item(clinic), **audit_fields(request, clinic, "clinics")}

def visit_item(visit):
    """Needs a visit from visit_rows."""
    return {
        "id": visit.pk, "status": visit.status, "pet_id": visit.pet_id, "pet_name": visit.pet.name,
        "clinic_name": visit.clinic.name, "clinic_id": visit.clinic_id,
        "clinician_name": person(visit.clinician), "clinician_id": visit.clinician_id,
        "occurred_at": when(visit.occurred_at),
        "status_label": visit.get_status_display(), "entry_type": visit.entry_type,
        "entry_type_label": visit.get_entry_type_display(), "reason": visit.reason,
        "presenting_concern": visit.presenting_concern,
    }

def visit_detail(request, visit):
    """Needs a visit from visit_rows."""
    return {
        **visit_item(visit),
        **audit_fields(request, visit, "visits"),
        "brought_in_by_id": visit.brought_in_by_id if visit.brought_in_by_id and access.records(request, Owner).filter(
            pk=visit.brought_in_by_id,
        ).exists() else None,
        "result": visit.result, "pre_visit_notes": visit.pre_visit_notes,
        "examination_findings": visit.examination_findings, "diagnostic_results": visit.diagnostic_results,
        "assessment": visit.assessment, "treatment": visit.treatment, "follow_up": visit.follow_up,
        "notes": visit.notes, "author": person(visit.created_by),
        "medications": [
            medication_detail(request, row) for row in access.records(request, Medication).filter(visit=visit).order_by("pk")
        ],
    }

def medication_is_active(medication):
    return (medication.status == Medication.Status.ACTIVE
            and (medication.ended_on is None or medication.ended_on >= timezone.localdate()))

def medication_detail(request, medication):
    return {
        **audit_fields(request, medication, "medications"),
        "id": medication.pk, "pet_id": medication.pet_id, "visit_id": medication.visit_id,
        "name": medication.name, "directions": medication.directions, "status": medication.status,
        "active": medication_is_active(medication), "started_on": day(medication.started_on),
        "ended_on": day(medication.ended_on),
        "status_label": medication.get_status_display(), "active_ingredient": medication.active_ingredient,
        "fda_application_number": medication.fda_application_number,
        "catalog_source": medication.catalog_source, "catalog_reference": medication.catalog_reference,
        "clinical_attention": medication.clinical_attention,
        "clinical_attention_label": medication.get_clinical_attention_display(),
    }

#whole responses
def dashboard(request, clinic_id=None):
    now = timezone.now()
    cutoff = now - datetime.timedelta(days=RECENT_RECORD_DAYS)
    assignment = access.for_request(request)
    pets = access.records(request, Pet)
    visits = access.records(request, Visit)
    medications = access.records(request, Medication)
    owners = access.records(request, Owner)
    upcoming = visits
    # Vets and front desk can look up every clinic, but their dashboard stays on their own clinic:
    # its patients and their owners, and upcoming visits (a vet's own; the whole clinic's for front desk).
    if assignment.clinic_id is not None and not assignment.is_admin:
        pets = pets.filter(clinic_id=assignment.clinic_id)
        visits = visits.filter(clinic_id=assignment.clinic_id)
        medications = medications.filter(pet__clinic_id=assignment.clinic_id)
        owners = owners.filter(clinic_id=assignment.clinic_id)  # a pet's owners are always at the pet's clinic
        upcoming = visits.filter(clinician_id=request.user.pk) if assignment.is_vet else visits
    upcoming = upcoming.filter(status__in=OPEN_STATUSES, occurred_at__gte=now)
    # An admin can narrow the upcoming visits to one clinic (the Upcoming Visit Clinic picker).
    if clinic_id is not None:
        upcoming = upcoming.filter(clinic_id=clinic_id)
    upcoming_visits = [visit_item(visit) for visit in visit_rows(upcoming).order_by("occurred_at", "pk")]
    upcoming_pet_ids = {visit["pet_id"] for visit in upcoming_visits}

    patient_rows = with_primary_owner(request, pets).order_by("name", "pk")
    patient_summaries = {pet.pk: pet_item(pet) for pet in patient_rows}
    upcoming_owner_ids = {
        link.owner_id
        for pet in patient_rows if pet.pk in upcoming_pet_ids
        for link in pet.primary_links
    }
    owners = [owner_item(owner) for owner in owners.order_by("last_name", "first_name", "pk")]
    recent_count = pets.filter(
        Q(updated_at__gt=cutoff)
        | Q(pk__in=visits.filter(updated_at__gt=cutoff).values("pet_id"))
        | Q(pk__in=medications.filter(updated_at__gt=cutoff).values("pet_id")),
    ).count()
    return {
        "patients": list(patient_summaries.values()),
        "upcoming_visits": upcoming_visits,
        "upcoming_visit_count": len(upcoming_visits),
        "upcoming_pets": [pet for pet in patient_summaries.values() if pet["id"] in upcoming_pet_ids],
        "upcoming_owners": [owner for owner in owners if owner["id"] in upcoming_owner_ids],
        "recent_record_count": recent_count,
        "recent_records": personal_recent_records(request, pets, visits, medications, patient_summaries, cutoff),
        "owners": owners,
    }


def personal_recent_records(request, pets, visits, medications, summaries, cutoff):
    # The current audit fields can attribute creation and the latest edit independently.
    activity_at = Case(When(updated_by=request.user, then="updated_at"), When(created_by=request.user, then="created_at"))
    last_visit = visits.filter(pet_id=OuterRef("pk")).annotate(activity_at=activity_at).filter(
        activity_at__gt=cutoff,
    ).order_by("-activity_at", "-pk")
    last_medication = medications.filter(pet_id=OuterRef("pk")).annotate(activity_at=activity_at).filter(
        activity_at__gt=cutoff,
    ).order_by("-activity_at", "-pk")
    recent = pets.annotate(
        last_pet_at=activity_at,
        last_visit_id=Subquery(last_visit.values("pk")[:1]),
        last_visit_at=Subquery(last_visit.values("activity_at")[:1]),
        last_medication_id=Subquery(last_medication.values("pk")[:1]),
        last_medication_at=Subquery(last_medication.values("activity_at")[:1]),
    ).annotate(last_record_at=Greatest(
        Coalesce("last_pet_at", cutoff), Coalesce("last_visit_at", cutoff), Coalesce("last_medication_at", cutoff),
    )).filter(last_record_at__gt=cutoff).order_by("-last_record_at", "-pk")[:RECENT_RECORD_LIMIT]
    recent = list(recent)
    recent_visits = visits.in_bulk([pet.last_visit_id for pet in recent if pet.last_visit_id])
    recent_medications = medications.in_bulk([pet.last_medication_id for pet in recent if pet.last_medication_id])
    return [
        latest_update(pet, summaries[pet.pk], recent_visits.get(pet.last_visit_id), recent_medications.get(pet.last_medication_id))
        for pet in recent if pet.pk in summaries
    ]


def latest_update(pet, summary, visit, medication):
    activity = None
    activity_updated = None
    if medication and (not visit or pet.last_medication_at >= pet.last_visit_at):
        activity = {
            "type": "medication", "id": medication.pk, "name": medication.name,
            "date": day(medication.started_on) or when(pet.last_medication_at),
        }
        activity_updated = pet.last_medication_at
    elif visit:
        activity = {"type": "visit", "id": visit.pk, "name": visit.reason, "date": when(visit.occurred_at)}
        activity_updated = pet.last_visit_at
    record = activity if activity_updated == pet.last_record_at else {"type": "pet", "id": pet.pk, "name": pet.name}
    return {
        **summary, "latest_clinical_activity": activity, "last_record_at": when(pet.last_record_at),
        "record_kind": record["type"], "record_id": record["id"], "record_label": record["name"],
    }


def clinicians(request):
    """Active, approved veterinarians in clinics visible to the requester."""
    accounts = get_user_model().objects.filter(
        is_active=True, profile__role=Profile.Role.VETERINARIAN, profile__approved_at__lte=timezone.now(),
        profile__clinic__in=access.for_request(request).home_clinics(),
    )
    return accounts.select_related("profile") if access.can_write(request, "visits") else accounts.none()

def options(request):
    assignment = access.for_request(request)
    clinics = list(assignment.home_clinics().order_by("name", "pk"))
    visit_assignment = None
    if assignment.can_write_resource("visits") and clinics:
        clinic = clinics[0] if len(clinics) == 1 else None
        visit_assignment = {
            "clinic_id": clinic.pk if clinic else None,
            "clinic_name": clinic.name if clinic else None,
            "clinician_id": request.user.pk,
            "clinician_name": person(request.user),
        }
    visits = assignment.editable_visits().select_related("pet").order_by("-occurred_at", "-pk")
    return {
        "owners": [owner_item(o) for o in access.records(request, Owner).order_by("last_name", "first_name", "pk")],
        "pets": [pet_item(p) for p in with_primary_owner(request, access.records(request, Pet)).order_by("name", "pk")],
        "clinics": [{"id": c.pk, "name": c.name} for c in clinics],
        "visit_assignment": visit_assignment,
        "clinicians": [{"id": a.pk, "name": person(a), "clinic_id": a.profile.clinic_id} for a in clinicians(request).order_by("pk")],
        "visits": [{"id": v.pk, "pet_id": v.pet_id, "name": f"{v.pet.name} · {v.reason}"} for v in visits],
        "species": choices(Pet.Species), "sex": choices(Pet.Sex),
        "reproductive_statuses": choices(Pet.Reproductive), "microchip_statuses": choices(Pet.Microchip),
        "entry_types": choices(Visit.EntryType), "health_states": choices(Pet.State),
        "visit_statuses": choices(Visit.Status), "medication_statuses": choices(Medication.Status),
    }

#reading form values; each check raises a ValidationError on its own field
def error(key, text):
    return ValidationError({key: text})

def refuse_unknown(body, writable):
    unknown = sorted(set(body) - writable - READ_ONLY_KEYS)
    if unknown:
        raise ValidationError({key: "This field can't be saved here." for key in unknown})

def text(body, key):
    """Text, where null means blank."""
    value = body[key]
    if value is None:
        return ""
    if not isinstance(value, str):
        raise error(key, "Enter text.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise error(key, "Enter valid text.") from None
    if "\x00" in value:
        raise error(key, "Text can't contain a NUL character.")
    return value.strip()

def texts(body, keys):
    return {key: text(body, key) for key in keys if key in body}

def choice(body, key):
    if not isinstance(body[key], str):
        raise error(key, "Choose one of the listed values.")
    return body[key]

def as_id(value):
    """A whole-number id, sent as a number or as digits (select boxes send text), or None."""
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,19}", value):
        value = int(value)
    if type(value) is int and 0 < value <= BIGINT_MAX:
        return value
    return None

def related(body, key, rows):
    """Find a relationship only among the rows visible to the requester."""
    pk = as_id(body.get(key))
    row = rows.filter(pk=pk).first() if pk else None
    if row is None:
        raise error(key, "Choose one of the listed records.")
    return row

def date_value(body, key):
    value = body[key]
    if value is None:
        return None
    try:
        if isinstance(value, str) and DATE_PATTERN.fullmatch(value):
            return datetime.date.fromisoformat(value)
    except ValueError:
        pass
    raise error(key, "Enter a date as YYYY-MM-DD.")

def moment(body, key):
    """ISO 8601 date and time with an offset or Z; a time without an offset is refused."""
    value = body.get(key)
    try:
        parsed = datetime.datetime.fromisoformat(value) if isinstance(value, str) and "T" in value else None
        if parsed is not None and parsed.tzinfo is not None:
            parsed.astimezone(datetime.timezone.utc)
            parsed.astimezone(timezone.get_current_timezone())
    except (OverflowError, ValueError):
        parsed = None
    if parsed is None or parsed.tzinfo is None:
        raise error(key, "Enter a date and time with its offset, such as 2026-12-02T10:00:00-05:00.")
    return parsed

def phone(value, key):
    try:
        return normalize_phone(value)
    except ValidationError as problem:
        raise ValidationError({key: problem.messages}) from None

def weight(value):
    if value is None:
        return None
    if type(value) not in (str, int, float):
        raise error("weight_lbs", "Enter a weight in pounds, more than 0 and less than 1000.")
    try:
        value = Decimal(str(value))
        if value.is_finite() and 0 < value < 1000:
            return value
    except InvalidOperation:
        pass
    raise error("weight_lbs", "Enter a weight in pounds, more than 0 and less than 1000.")
