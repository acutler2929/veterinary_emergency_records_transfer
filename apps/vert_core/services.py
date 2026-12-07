"""The one place owners, pets, their links and their clinical records are created or changed.
every active pet has at least one primary owner;
a pet has allergy or condition entries only when that category's state is `recorded`;
a medication's visit belongs to the same pet as the medication;
whoever brought the pet in is linked to that pet.
Every function runs in one transaction and records who did it (`actor`, an account or None).
"""
import datetime
import re
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from .models import Clinic, HealthEntry, Medication, Owner, Pet, PetOwnership, Visit
from .normalize import normalize_email, normalize_phone

PET_OPTIONAL_FIELDS = {
    "breed", "sex", "reproductive_status", "is_birth_date_estimated", "weight_lbs", "color_markings",
    "microchip_status", "microchip_id", "photo", "notes", "adopted", "age", "procedures",
    "allergies_state", "chronic_conditions_state", "procedures_state",
}
MICROCHIP_FORMAT = r"[0-9A-Z]{9,15}"

def clean_microchip_id(raw):
    """Strip spaces and dashes and upper-case; empty becomes None."""
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise ValidationError("Enter the microchip ID as text.")
    text = re.sub(r"[\s\-]", "", raw).upper()
    if text == "":
        return None
    if not re.fullmatch(MICROCHIP_FORMAT, text):
        raise ValidationError("A microchip ID is 9 to 15 letters or digits.")
    return text

def refuse_if_archived(row, label):
    # Read the database, not the object passed in, which may be out of date.
    if type(row).objects.filter(pk=row.pk, archived_at__isnull=False).exists():
        raise ValidationError(f"This {label} is archived.")

def require(value, model, label, optional=False):
    # A wrong kind of object, or one never saved, would otherwise fail with ValueError or AttributeError.
    if value is None and optional:
        return
    if not isinstance(value, model) or value.pk is None:
        raise ValidationError(f"Choose a saved {label}.")

def require_actor(actor):
    # None (seed data, migrations) or a saved account; AnonymousUser and the like are refused.
    require(actor, get_user_model(), "account", optional=True)

def refuse_nul(*values):
    # PostgreSQL text can't hold NUL; refuse it here instead of letting it escape as a DataError.
    for value in values:
        if isinstance(value, str) and "\x00" in value:
            raise ValidationError("Text can't contain a NUL character.")

def require_text(value, label):
    # full_clean() skips blank-allowed fields whose value is None, so refuse non-text here.
    if not isinstance(value, str):
        raise ValidationError(f"Enter the {label} as text.")
    refuse_nul(value)
    return value.strip()

def require_date(value, label):
    # A datetime is a kind of date in Python, so it is refused by name.
    if value is not None and (not isinstance(value, datetime.date) or isinstance(value, datetime.datetime)):
        raise ValidationError(f"Enter the {label} as a date.")

@transaction.atomic
def create_owner(*, first_name, last_name, actor, phone="", email="", address="", emergency_contact_name="", emergency_contact_phone="", notes="", user=None, clinic=None):
    require_actor(actor)
    if clinic is not None:
        clinic = lock_for_update(Clinic, clinic, "clinic")
    refuse_nul(first_name, last_name, phone, email, address, emergency_contact_name, emergency_contact_phone, notes)
    # full_clean() skips blank-allowed fields whose value is None, so refuse non-text here.
    for label, value in (("address", address), ("emergency contact name", emergency_contact_name), ("notes", notes)):
        if not isinstance(value, str):
            raise ValidationError(f"Enter the {label} as text.")
    owner = Owner(
        user=user, clinic=clinic, first_name=require_text(first_name, "first name"),
        last_name=require_text(last_name, "last name"), phone=normalize_phone(phone),
        email=normalize_email(email), address=address, emergency_contact_name=emergency_contact_name,
        emergency_contact_phone=normalize_phone(emergency_contact_phone), notes=notes,
        created_by=actor, updated_by=actor,
    )
    owner.full_clean()  # bad values raise ValidationError here, not a database error
    owner.save()
    return owner

@transaction.atomic
def create_pet(*, primary_owner, name, species, actor, date_of_birth=None, clinic=None, **fields):
    """Create the pet and its primary link together: if either insert fails, neither is kept."""
    unknown = sorted(set(fields) - PET_OPTIONAL_FIELDS)
    if unknown:
        raise TypeError(f"create_pet() got unknown pet fields: {', '.join(unknown)}")
    require_actor(actor)
    primary_owner = lock_for_update(Owner, primary_owner, "owner")
    clinic = clinic if clinic is not None else primary_owner.clinic
    if clinic is not None:
        clinic = lock_for_update(Clinic, clinic, "clinic")
    if primary_owner.clinic_id != (clinic.pk if clinic else None):
        raise ValidationError({"owner_id": "Choose an owner from the same clinic as the pet."})
    refuse_nul(name, species, *fields.values())
    validate_birth_date(date_of_birth, fields.get("is_birth_date_estimated", False))
    if "microchip_id" in fields:
        fields["microchip_id"] = clean_microchip_id(fields["microchip_id"])
    if fields.get("microchip_id") and fields.get("microchip_status") != "yes":
        raise ValidationError("A microchip ID can only be saved when the microchip status is yes.")

    if isinstance(name, str):
        name = name.strip()
    if species != Pet.Species.DOG:
        fields["adopted"] = None
    pet = Pet(name=name, species=species, clinic=clinic, date_of_birth=date_of_birth, created_by=actor, updated_by=actor, **fields)
    pet.full_clean()  # bad values (including a duplicate microchip ID) raise ValidationError here
    pet.save()
    PetOwnership.objects.create(pet=pet, owner=primary_owner, is_primary=True, created_by=actor, updated_by=actor)
    return pet

def validate_birth_date(value, estimated):
    require_date(value, "date of birth")
    if value and value > timezone.localdate():
        raise ValidationError({"date_of_birth": "Date of birth cannot be in the future."})
    if estimated and value is None:
        raise ValidationError({"is_birth_date_estimated": "Enter the estimated date of birth."})


@transaction.atomic
def link_owner(pet, owner, *, is_primary=False, actor, archive_previous=False):
    """Link an owner to a pet and return the link.
    A pair that is already linked is never duplicated. If is_primary=True is asked for and the existing
    link is not primary, it is promoted through set_primary. An existing primary link is never demoted
    here: is_primary=False leaves it as it is (use set_primary).
    """
    require_actor(actor)
    pet = lock_for_update(Pet, pet, "pet")
    owner = lock_for_update(Owner, owner, "owner")
    if pet.clinic_id != owner.clinic_id:
        raise ValidationError({"owner_id": "Choose an owner from the same clinic as the pet."})
    link, created = PetOwnership.objects.get_or_create(
        pet=pet, owner=owner, defaults={"created_by": actor, "updated_by": actor})
    if is_primary and (not link.is_primary or link.archived_at):
        return set_primary(link, True, actor=actor, archive_previous=archive_previous)
    if not created and link.archived_at:
        link.is_primary = False
        link.archived_at = None
        link.updated_by = actor
        link.save(update_fields=["is_primary", "archived_at", "updated_by", "updated_at"])
    return link

@transaction.atomic
def set_primary(link, is_primary, *, actor, archive_previous=False):
    """Mark a link primary or not. Refuses to clear the pet's last primary link"""
    require_actor(actor)
    require(link, PetOwnership, "link")
    lock_for_update(Pet, link.pet, "pet")
    others = PetOwnership.objects.filter(pet_id=link.pet_id, is_primary=True, archived_at__isnull=True).exclude(pk=link.pk)
    if not is_primary:
        if not others.exists():
            raise ValidationError("A pet must keep at least one primary owner.")
    else:
        now = timezone.now()
        if archive_previous:
            others.update(archived_at=now, updated_by=actor, updated_at=now)
        else:
            others.update(is_primary=False, updated_by=actor, updated_at=now)
        link.archived_at = None
    link.is_primary = is_primary
    link.updated_by = actor
    link.save(update_fields=["is_primary", "archived_at", "updated_by", "updated_at"])
    return link

# The pet column that holds each health category's state.
HEALTH_STATE_COLUMNS = {"allergy": "allergies_state", "chronic_condition": "chronic_conditions_state"}
# Optional visit text columns save_visit accepts; anything else is refused rather than ignored.
VISIT_TEXT_FIELDS = {"result", "pre_visit_notes", "presenting_concern", "examination_findings", "diagnostic_results", "assessment", "treatment", "follow_up", "notes"}
VISIT_OPTIONAL_FIELDS = VISIT_TEXT_FIELDS | {"entry_type", "status"}
# Marks a keyword the caller left out, so an update changes only what was passed (None is a real value).
UNSET = object()

def passed(**values):
    return {name: value for name, value in values.items() if value is not UNSET}

def refuse_missing(function, required, given):
    missing = [name for name in required if name not in given]
    if missing:
        raise TypeError(f"{function}() missing required arguments: {', '.join(missing)}")

def clean_health_names(names):
    """Strip each name, refuse non-text and blank ones, and drop repeats ignoring case (first spelling wins)."""
    if isinstance(names, str) or names is None:
        raise ValidationError("Give the names as a list.")
    try:
        names = list(names)
    except TypeError:
        raise ValidationError("Give the names as a list.") from None
    cleaned = {}
    for raw in names:
        name = require_text(raw, "name")
        if not name:
            raise ValidationError("A name can't be blank.")
        cleaned.setdefault(name.lower(), name)
    return cleaned

@transaction.atomic
def set_health(pet, category, state, names=(), *, actor):
    """Set one health category's state and make the pet's active entries match `names`
    Matching entries (ignoring case) are kept, missing ones are created, and the rest are archived, never
    deleted. A state other than `recorded` takes no names and so archives every active entry in the category.
    Returns the active entries.
    """
    require_actor(actor)
    require(pet, Pet, "pet")
    if not isinstance(category, str) or category not in HEALTH_STATE_COLUMNS:
        raise ValidationError("The category must be allergy or chronic_condition.")
    if not isinstance(state, str) or state not in Pet.State.values:
        raise ValidationError("The state must be unknown, absent or recorded.")
    wanted = clean_health_names(names)
    if state != Pet.State.RECORDED and wanted:
        raise ValidationError("Names can only be saved when the state is recorded.")
    if state == Pet.State.RECORDED and not wanted:
        raise ValidationError("Describe the recorded finding.")
    # Lock the pet first so two people saving the same category can't both add entries.
    locked = Pet.objects.select_for_update().get(pk=pet.pk)
    if locked.archived_at is not None:
        raise ValidationError("This pet is archived.")
    column = HEALTH_STATE_COLUMNS[category]
    setattr(locked, column, state)
    locked.updated_by = actor
    locked.save(update_fields=[column, "updated_by", "updated_at"])
    setattr(pet, column, state)
    active = {}
    for entry in HealthEntry.objects.filter(pet=locked, category=category, archived_at__isnull=True):
        if entry.name.lower() in wanted:
            active[entry.name.lower()] = entry
        else:
            entry.archived_at = timezone.now()
            entry.updated_by = actor
            entry.save(update_fields=["archived_at", "updated_by", "updated_at"])
    for key, name in wanted.items():
        if key not in active:
            entry = HealthEntry(pet=locked, category=category, name=name, created_by=actor, updated_by=actor)
            entry.full_clean()
            entry.save()
            active[key] = entry
    return [active[key] for key in wanted]

def lock_for_update(model, row, label):
    """Re-read the row under a lock; the caller's copy may be stale. An archived row is not edited."""
    require(row, model, label)
    locked = model.objects.select_for_update().get(pk=row.pk)
    if locked.archived_at is not None:
        raise ValidationError(f"This {label} is archived.")
    return locked

@transaction.atomic
def save_visit(*, actor, visit=None, pet=UNSET, clinic=UNSET, occurred_at=UNSET, reason=UNSET, clinician=UNSET, brought_in_by=UNSET, **fields):
    """Create a visit, or update `visit` when given, and return the saved row
    Creating needs pet, clinic, occurred_at and reason. Updating changes only the values passed, on the
    locked row. The pet can't change, because medications point at the visit. Whoever brought the pet
    in is linked to it (not as primary) if they aren't already.
    """
    unknown = sorted(set(fields) - VISIT_OPTIONAL_FIELDS)
    if unknown:
        raise TypeError(f"save_visit() got unknown visit fields: {', '.join(unknown)}")
    given = passed(pet=pet, clinic=clinic, occurred_at=occurred_at, reason=reason, clinician=clinician, brought_in_by=brought_in_by)
    given.update(fields)
    if visit is None:
        refuse_missing("save_visit", ("pet", "clinic", "occurred_at", "reason"), given)
    require_actor(actor)
    if "pet" in given:
        require(given["pet"], Pet, "pet")
    if "clinic" in given:
        require(given["clinic"], Clinic, "clinic")
    if "clinician" in given:
        require(given["clinician"], get_user_model(), "clinician", optional=True)
    if "brought_in_by" in given:
        require(given["brought_in_by"], Owner, "owner", optional=True)
    if "occurred_at" in given and (not isinstance(given["occurred_at"], datetime.datetime) or timezone.is_naive(given["occurred_at"])):
        raise ValidationError("Enter the visit time as a date and time with a time zone.")
    for name in ({"reason"} | VISIT_TEXT_FIELDS) & set(given):
        given[name] = require_text(given[name], name.replace("_", " "))
    if visit is None:
        row = Visit(created_by=actor)
        given["pet"] = lock_for_update(Pet, given["pet"], "pet")
        if given["pet"].clinic_id != given["clinic"].pk:
            raise ValidationError({"clinic_id": "Choose the clinic responsible for this pet."})
    else:
        row = lock_for_update(Visit, visit, "visit")
        if "pet" in given and given["pet"].pk != row.pet_id:
            raise ValidationError("A visit can't be moved to a different pet.")
        if "clinic" in given and given["clinic"].pk != row.clinic_id:
            raise ValidationError({"clinic_id": "A visit can't be moved to a different clinic."})
    # Related rows must be active when first set; an old visit keeps a clinic or owner archived since.
    for name, label in (("pet", "pet"), ("clinic", "clinic"), ("brought_in_by", "owner")):
        value = given.get(name)
        if value is not None and (visit is None or getattr(row, f"{name}_id") != value.pk):
            refuse_if_archived(value, label)
    for name, value in given.items():
        setattr(row, name, value)
    row.updated_by = actor
    row.full_clean()  # bad values raise ValidationError here, not a database error
    owner = given.get("brought_in_by")
    if owner is not None and not PetOwnership.objects.filter(pet_id=row.pet_id, owner=owner, archived_at__isnull=True).exists():
        link_owner(row.pet, owner, is_primary=False, actor=actor)
    if visit is None:
        row.save()
    else:
        row.save(update_fields=[*given, "updated_by", "updated_at"])
    return row

@transaction.atomic
def save_medication(*, actor, medication=None, pet=UNSET, name=UNSET, directions=UNSET, visit=UNSET, status=UNSET, started_on=UNSET, ended_on=UNSET, catalog_selection=None):
    """Create a medication, or update `medication` when given, and return the saved row
    Creating needs pet, name and directions. Updating changes only the values passed, on the locked row.
    The visit, if any, must belong to the same pet and be active when set, and the pet can't change.
    """
    given = passed(pet=pet, name=name, directions=directions, visit=visit, status=status, started_on=started_on, ended_on=ended_on)
    if catalog_selection:
        given.update({field: catalog_selection[field] for field in CATALOG_FIELDS})
    if medication is None:
        refuse_missing("save_medication", ("pet", "name", "directions"), given)
    require_actor(actor)
    if "pet" in given:
        require(given["pet"], Pet, "pet")
    if "visit" in given:
        require(given["visit"], Visit, "visit", optional=True)
    for field, label in (("name", "medication name"), ("directions", "directions"), ("status", "status")):
        if field in given:
            given[field] = require_text(given[field], label)
    for field, label in (("started_on", "start date"), ("ended_on", "end date")):
        if field in given:
            require_date(given[field], label)
    if medication is None:
        row = Medication(created_by=actor)
        given["pet"] = lock_for_update(Pet, given["pet"], "pet")
    else:
        row = lock_for_update(Medication, medication, "medication")
        if "pet" in given and given["pet"].pk != row.pet_id:
            raise ValidationError("A medication can't be moved to a different pet.")
    new_visit = given.get("visit")
    if new_visit is not None:
        new_visit = lock_for_update(Visit, new_visit, "visit")
        given["visit"] = new_visit
        pet_id = given["pet"].pk if medication is None else row.pet_id
        if new_visit.pet_id != pet_id:
            raise ValidationError("That visit belongs to a different pet.")
    original = (row.name, row.catalog_reference)
    if not catalog_selection and "name" in given and given["name"] != row.name:
        given.update({field: "" for field in CATALOG_FIELDS if field != "name"})
    for field, value in given.items():
        setattr(row, field, value)
    if original != (row.name, row.catalog_reference):
        row.clinical_attention = Medication.ClinicalAttention.NOT_REVIEWED
        given["clinical_attention"] = row.clinical_attention
    if row.started_on and row.ended_on and row.ended_on < row.started_on:
        raise ValidationError({"ended_on": "The end date cannot precede the start date."})
    row.updated_by = actor
    row.full_clean()  # bad values, including an end date before the start date, raise ValidationError
    if medication is None:
        row.save()
    else:
        row.save(update_fields=[*given, "updated_by", "updated_at"])
    return row

CATALOG_FIELDS = ("name", "active_ingredient", "fda_application_number", "catalog_source", "catalog_reference")

@transaction.atomic
def update_owner(owner, *, actor, first_name=UNSET, last_name=UNSET, phone=UNSET, email=UNSET, address=UNSET, emergency_contact_name=UNSET, emergency_contact_phone=UNSET, notes=UNSET):
    """Change only the values passed, on the locked row, and return it. Phones and email are cleaned as in create_owner."""
    given = passed(first_name=first_name, last_name=last_name, phone=phone, email=email, address=address, emergency_contact_name=emergency_contact_name, emergency_contact_phone=emergency_contact_phone, notes=notes)
    require_actor(actor)
    refuse_nul(*given.values())
    for name in {"first_name", "last_name", "address", "emergency_contact_name", "notes"} & set(given):
        given[name] = require_text(given[name], name.replace("_", " "))
    if "email" in given:
        given["email"] = normalize_email(given["email"])
    if "emergency_contact_phone" in given:
        given["emergency_contact_phone"] = normalize_phone(given["emergency_contact_phone"])
    if "phone" in given:
        given["phone"] = normalize_phone(given["phone"])
    row = lock_for_update(Owner, owner, "owner")
    for name, value in given.items():
        setattr(row, name, value)
    row.updated_by = actor
    row.full_clean()
    row.save(update_fields=[*given, "updated_by", "updated_at"])
    return row

# Pet columns update_pet accepts. Health states change through set_health (R2), owners through link_owner (R1).
PET_UPDATE_FIELDS = (PET_OPTIONAL_FIELDS - {"allergies_state", "chronic_conditions_state"}) | {"name", "species", "date_of_birth"}

def set_pet_photo(pet, photo, *, actor):
    """Give the pet a new photo (an uploaded file), or remove it with photo=None, and return the pet.
    The photo is checked and cleaned first; the old file is deleted only once the change is saved."""
    from . import pet_photos

    content = pet_photos.clean_photo(photo) if photo is not None else None
    with transaction.atomic():
        row = lock_for_update(Pet, pet, "pet")
        old = row.photo
        new = pet_photos.save_photo(content) if content is not None else ""
        try:
            row = update_pet(row, actor=actor, photo=new)
        except Exception:
            pet_photos.delete_photo(new)
            raise
        if old and old != new:
            transaction.on_commit(lambda: pet_photos.delete_photo(old))
    return row


@transaction.atomic
def update_pet(pet, *, actor, **fields):
    """Change only the pet columns passed, on the locked row, and return it.
    A new microchip ID with no status passed sets the status to yes; clearing the ID turns yes into unknown.
    """
    unknown = sorted(set(fields) - PET_UPDATE_FIELDS)
    if unknown:
        raise TypeError(f"update_pet() got unknown pet fields: {', '.join(unknown)}")
    require_actor(actor)
    refuse_nul(*fields.values())
    for name in {"name", "breed", "color_markings", "photo", "notes", "age", "procedures"} & set(fields):
        fields[name] = require_text(fields[name], name.replace("_", " "))
    if "is_birth_date_estimated" in fields and not isinstance(fields["is_birth_date_estimated"], bool):
        raise ValidationError("The estimated flag must be true or false.")
    if isinstance(fields.get("weight_lbs"), bool):  # True would otherwise be saved as 1 lb
        raise ValidationError("Enter the weight as a number.")
    if "microchip_id" in fields:
        fields["microchip_id"] = clean_microchip_id(fields["microchip_id"])
    row = lock_for_update(Pet, pet, "pet")
    if fields.get("species", row.species) != Pet.Species.DOG:
        fields["adopted"] = None
    if fields.get("date_of_birth", row.date_of_birth) is None and "is_birth_date_estimated" not in fields:
        fields["is_birth_date_estimated"] = False
    validate_birth_date(fields.get("date_of_birth", row.date_of_birth), fields.get("is_birth_date_estimated", row.is_birth_date_estimated))
    if "microchip_id" in fields and "microchip_status" not in fields:
        if fields["microchip_id"] is not None:
            fields["microchip_status"] = Pet.Microchip.YES
        elif row.microchip_status == Pet.Microchip.YES:
            fields["microchip_status"] = Pet.Microchip.UNKNOWN
    for name, value in fields.items():
        setattr(row, name, value)
    row.updated_by = actor
    row.full_clean()  # bad values (including a duplicate microchip ID) raise ValidationError here
    row.save(update_fields=[*fields, "updated_by", "updated_at"])
    return row


class ArchiveConflict(ValidationError):
    pass


@transaction.atomic
def archive_record(row, *, actor):
    """Archive an active record once dependencies permit it. Keep linked history."""
    require_actor(actor)
    row = lock_for_update(type(row), row, row._meta.model_name)
    if isinstance(row, Owner) and row.ownerships.filter(
        archived_at__isnull=True, pet__archived_at__isnull=True,
    ).exists():
        raise ArchiveConflict("Reassign or archive this owner's active pets first.")
    if isinstance(row, Visit) and row.medications.filter(archived_at__isnull=True).exists():
        raise ArchiveConflict("Update or archive this visit's associated medications first.")
    row.archived_at = timezone.now()
    row.updated_by = actor
    row.save(update_fields=["archived_at", "updated_by", "updated_at"])
    return row

@transaction.atomic
def save_clinic(*, actor, clinic=None, name=UNSET, address=UNSET, phone=UNSET):
    """Create a clinic, or update `clinic` when given, and return the saved row. Creating needs a name."""
    given = passed(name=name, address=address, phone=phone)
    if clinic is None:
        refuse_missing("save_clinic", ("name",), given)
    require_actor(actor)
    refuse_nul(*given.values())
    for field in {"name", "address"} & set(given):
        given[field] = require_text(given[field], field)
    if "phone" in given:
        given["phone"] = normalize_phone(given["phone"])
    row = Clinic(created_by=actor) if clinic is None else lock_for_update(Clinic, clinic, "clinic")
    # uq_clinic_name_lower would give an unnamed error; this one lands on the name field.
    if "name" in given and Clinic.objects.filter(name__iexact=given["name"]).exclude(pk=row.pk).exists():
        raise ValidationError({"name": "Another clinic already has this name."})
    for field, value in given.items():
        setattr(row, field, value)
    row.updated_by = actor
    row.full_clean()
    if clinic is None:
        row.save()
    else:
        row.save(update_fields=[*given, "updated_by", "updated_at"])
    return row
