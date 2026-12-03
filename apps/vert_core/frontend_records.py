"""Field names follow Jake's frontend/src/preview/sampleData.js and forms/fields.js."""
import calendar
import datetime
import re
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db.models import Prefetch
from django.utils import timezone
from . import access
from .models import Clinic, HealthEntry, Medication, Owner, Pet, PetOwnership, Visit
from .normalize import normalize_phone

OPEN_STATUSES = ("scheduled", "checked_in", "in_progress")
RECENT_RECORD_LIMIT = 5
PROCEDURE_LIMIT = 5
AGE_PATTERN = re.compile(r"(\d+)\s+(year|month|week)s?", re.IGNORECASE)
# Keys a detail response returns. A form may send them back; they are ignored, never saved.
READ_ONLY_KEYS = {"id", "owner_name", "pet_name", "clinic_name", "clinician_name", "author", "updated_at", "active", "visits", "medications", "pets", "photo_url", "permissions"}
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
    return age_text(pet.date_of_birth, timezone.localdate()) if pet.is_birth_date_estimated else None

#querysets with what each shape needs, so no shape queries per row
def with_primary_owner(pets):
    primary = PetOwnership.objects.filter(is_primary=True).select_related("owner").order_by("pk")
    return pets.prefetch_related(Prefetch("ownerships", queryset=primary, to_attr="primary_links"))

def visit_rows(visits):
    return visits.select_related("pet", "clinic", "clinician", "created_by")

def pet_detail_rows(pets):
    return with_primary_owner(pets).prefetch_related(
        Prefetch("health_entries", queryset=HealthEntry.objects.filter(archived_at__isnull=True).order_by("pk"), to_attr="active_entries"),
        Prefetch("visits", queryset=visit_rows(Visit.objects.filter(archived_at__isnull=True)) .order_by("-occurred_at", "-pk"), to_attr="open_visits"),
        Prefetch("medications", queryset=Medication.objects.filter(archived_at__isnull=True).order_by("-pk"), to_attr="open_medications"),
    )

#shapes
def owner_item(owner):
    return {
        "id": owner.pk, "name": owner_name(owner), "first_name": owner.first_name, "last_name": owner.last_name,
        "email": owner.email, "phone": owner.phone, "address": owner.address,
        "emergency_contact_name": owner.emergency_contact_name,
        "emergency_contact_phone": owner.emergency_contact_phone, "notes": owner.notes,
    }

def owner_detail(request, owner):
    pets = with_primary_owner(Pet.objects.filter(archived_at__isnull=True, ownerships__owner=owner))
    data = owner_item(owner)
    data["permissions"] = {"update": access.can_write(request, "owners")}
    data["pets"] = [pet_item(pet) for pet in pets.order_by("name", "pk")]
    return data

def pet_item(pet):
    link = pet.primary_links[0] if pet.primary_links else None
    return {
        "id": pet.pk, "name": pet.name, "species": pet.species, "breed": pet.breed,
        "owner_id": link.owner_id if link else None, "owner_name": owner_name(link.owner) if link else None,
        "microchip_id": pet.microchip_id,
    }

def procedures_text(visits):
    """The 5 newest procedure entries among `visits` (newest first), one per line. None if none."""
    lines = [f"{timezone.localtime(v.occurred_at).date().isoformat()} {v.reason}"
             for v in visits if v.entry_type == Visit.EntryType.PROCEDURE][:PROCEDURE_LIMIT]
    return "\n".join(lines) or None

def critical(pet):
    def names(category):
        return ", ".join(e.name for e in pet.active_entries if e.category == category) or None
    
    active = [m.name for m in pet.open_medications if medication_is_active(m)]
    return {
        "allergies": {"state": pet.allergies_state, "text": names(HealthEntry.Category.ALLERGY)},
        "chronic_conditions": {"state": pet.chronic_conditions_state, "text": names(HealthEntry.Category.CHRONIC_CONDITION)},
        "procedures": {"state": pet.procedures_state, "text": procedures_text(pet.open_visits)},
        "medications": {"state": "recorded" if active else "unknown", "text": ", ".join(active) or None},
    }

def pet_detail(request, pet):
    """Needs a pet from pet_detail_rows."""
    data = pet_item(pet)
    data.update({
        "date_of_birth": None if pet.is_birth_date_estimated else day(pet.date_of_birth),
        "age": shown_age(pet),
        "weight_lbs": float(pet.weight_lbs) if pet.weight_lbs is not None else None,
        "sex": pet.sex, "color_markings": pet.color_markings, "notes": pet.notes,
        "photo_url": None,  # photo upload is a later task
        "permissions": {"update": access.can_write(request, "pets")},
        "critical": critical(pet),
        "visits": [visit_item(visit) for visit in pet.open_visits],
        "medications": [medication_detail(request, m) for m in pet.open_medications],
    })
    return data

def clinic_item(clinic):
    return {"id": clinic.pk, "name": clinic.name, "address": clinic.address, "phone": clinic.phone}

def clinic_detail(request, clinic):
    return {**clinic_item(clinic), "permissions": {"update": access.can_write(request, "clinics")}}

def visit_item(visit):
    """Needs a visit from visit_rows."""
    return {
        "id": visit.pk, "status": visit.status, "pet_id": visit.pet_id, "pet_name": visit.pet.name,
        "clinic_name": visit.clinic.name, "clinician_name": person(visit.clinician),
        "occurred_at": when(visit.occurred_at),
    }

def visit_detail(request, visit):
    """Needs a visit from visit_rows."""
    return {
        "id": visit.pk, "pet_id": visit.pet_id, "pet_name": visit.pet.name, "clinic_id": visit.clinic_id,
        "clinic_name": visit.clinic.name, "clinician_id": visit.clinician_id,
        "clinician_name": person(visit.clinician), "occurred_at": when(visit.occurred_at), "status": visit.status,
        "entry_type": visit.entry_type, "reason": visit.reason, "presenting_concern": visit.presenting_concern,
        "examination_findings": visit.examination_findings, "diagnostic_results": visit.diagnostic_results,
        "assessment": visit.assessment, "treatment": visit.treatment, "follow_up": visit.follow_up,
        "notes": visit.notes, "author": person(visit.created_by), "updated_at": when(visit.updated_at),
        "permissions": {"update": access.can_write(request, "visits")},
    }

def medication_is_active(medication):
    return (medication.status == Medication.Status.ACTIVE
            and (medication.ended_on is None or medication.ended_on >= timezone.localdate()))

def medication_detail(request, medication):
    return {
        "id": medication.pk, "pet_id": medication.pet_id, "visit_id": medication.visit_id,
        "name": medication.name, "directions": medication.directions, "status": medication.status,
        "active": medication_is_active(medication), "started_on": day(medication.started_on),
        "ended_on": day(medication.ended_on),
        "permissions": {"update": access.can_write(request, "medications")},
    }

#whole responses
def dashboard(request):
    pets = with_primary_owner(access.records(request, Pet))
    start_of_today = timezone.make_aware(datetime.datetime.combine(timezone.localdate(), datetime.time.min))
    upcoming = visit_rows(access.records(request, Visit)).filter(status__in=OPEN_STATUSES, occurred_at__gte=start_of_today).order_by("occurred_at", "pk")
    recent = access.records(request, Pet).order_by("-updated_at", "-pk")[:RECENT_RECORD_LIMIT]
    owners = access.records(request, Owner).order_by("last_name", "first_name", "pk")
    return {
        "patients": [{key: value for key, value in pet_item(pet).items() if key != "owner_id"} for pet in pets.order_by("name", "pk")],
        "upcoming_visits": [{key: value for key, value in visit_item(visit).items() if key != "clinic_name"} for visit in upcoming],
        "recent_records": [{"id": pet.pk, "name": pet.name} for pet in recent],
        "owners": [{"id": o.pk, "name": owner_name(o), "email": o.email, "phone": o.phone} for o in owners],
    }

def clinicians():
    """Active accounts with an approved veterinarian profile: the only valid visit clinicians."""
    return get_user_model().objects.filter(is_active=True, profile__role="veterinarian", profile__approved_at__isnull=False)

def options(request):
    visits = access.records(request, Visit).select_related("pet").order_by("-occurred_at", "-pk")
    return {
        "owners": [{"id": o.pk, "name": owner_name(o)} for o in access.records(request, Owner).order_by("last_name", "first_name", "pk")],
        "pets": [{"id": p.pk, "name": p.name} for p in access.records(request, Pet).order_by("name", "pk")],
        "clinics": [{"id": c.pk, "name": c.name} for c in access.records(request, Clinic).order_by("name", "pk")],
        "clinicians": [{"id": a.pk, "name": person(a)} for a in clinicians().order_by("pk")],
        "visits": [{"id": v.pk, "name": f"{timezone.localtime(v.occurred_at).date().isoformat()} {v.pet.name}: " f"{v.reason}"} for v in visits],
        "species": choices(Pet.Species), "sex": choices(Pet.Sex),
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
    if "\x00" in value:
        raise error(key, "Text can't contain a NUL character.")
    return value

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

def related(body, key, rows, current=None):
    """The row a related id names. The row already stored is kept even if archived since; a new one must be
    in `rows`, which the caller limits to active rows."""
    pk = as_id(body.get(key))
    if current is not None and pk == current.pk:
        return current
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
    except ValueError:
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
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value < 1000:
        raise error("weight_lbs", "Enter a weight in pounds, more than 0 and less than 1000.")
    return Decimal(str(value))