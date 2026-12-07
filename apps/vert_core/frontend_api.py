"""JSON endpoints the React pages call to read and save records
Access questions go to access.py, the JSON shapes come from frontend_records.py, and every write goes
through services.py with the signed-in account as the actor.
"""
import functools
import json
from django.contrib.auth import get_user_model
from django.core.exceptions import RequestDataTooBig, ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.http import FileResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from . import access, pet_photos, services
from . import frontend_records as shapes
from .models import Clinic, Medication, Owner, Pet, Visit

MAX_BODY_BYTES = 64 * 1024

#responses
def message(status, text, errors=None):
    data = {"message": text}
    if errors is not None:
        data["errors"] = errors
    return JsonResponse(data, status=status)

def bad_body(text):
    return message(400, text, {"__all__": [{"message": text}]})

def forbidden():
    return message(403, "This account is not allowed to do that.")

def not_found():
    return message(404, "That record was not found.")

def endpoint(resource, *methods):
    """Wrap a view: never cached, CSRF-checked on writes, then 405, 401 and 403 answered in JSON.
    A GET needs read access to `resource`; any other method needs write access.
    """
    def wrap(view):
        @functools.wraps(view)
        def checked(request, *args, **kwargs):
            if request.method not in methods:
                response = message(405, "This method is not allowed here.")
                response["Allow"] = ", ".join(methods)
                return response
            if not request.user.is_authenticated:
                return message(401, "Sign in to see records.")
            if request.method == "GET":
                allowed = access.can_read(request, resource)
            else:
                allowed = access.can_write(request, resource)
            if not allowed:
                return forbidden()
            return view(request, *args, **kwargs)
        return never_cache(csrf_protect(checked))
    return wrap

def find(rows, pk):
    """The row with this id among `rows`, or None."""
    return rows.filter(pk=pk).first() if 0 < pk <= shapes.BIGINT_MAX else None

#reading the request
def refuse_constant(name):
    raise ValueError(f"{name} is not a number")  # json.loads would otherwise accept NaN and Infinity

def read_json(request):
    """The body as a dict and None, or None and a 400 response."""
    if request.content_type != "application/json":
        return None, message(415, "Send an application/json object.")
    try:
        if int(request.META.get("CONTENT_LENGTH") or 0) > MAX_BODY_BYTES or len(request.body) > MAX_BODY_BYTES:
            return None, message(413, "Request is too large.")
    except (RequestDataTooBig, ValueError):
        return None, message(413, "Request is too large.")
    try:
        data = json.loads(request.body, parse_constant=refuse_constant)
    except (ValueError, RecursionError):  # includes bad JSON and bytes that are not UTF-8
        data = None
    if not isinstance(data, dict):
        return None, bad_body("Send a JSON object.")
    return data, None

def field_errors(error, body, names):
    """{field: [{"message": ...}]} with the form's field names: `names` maps model fields the form calls something
    else (a field the request sent keeps its own name). A message that names no field goes to "__all__"."""
    if not hasattr(error, "error_dict"):
        return {"__all__": [{"message": text} for text in error.messages]}
    errors = {}
    for field, problems in error.error_dict.items():
        key = field if field in body or field == "__all__" else names.get(field, field)
        for problem in problems:
            errors.setdefault(key, []).extend({"message": text} for text in problem.messages)
    return errors

def save(request, writer, names, respond, row=None):
    """Run `writer` in one transaction on the locked row, and answer 201 (create) or 200 (update), or 400."""
    body, refused = read_json(request)
    if refused:
        return refused
    try:
        with transaction.atomic():
            if row is not None:
                row = lock_record(request, row)
                if row is None:
                    return not_found()
                # Everyone can look records up, but only some may change them (see access.can_edit).
                if not access.can_edit(request, row):
                    return forbidden()
                conflict = check_version(row, body)
                if conflict:
                    return conflict
            saved = writer(request, body, row)
            return JsonResponse(respond(request, saved.pk), status=201 if row is None else 200)
    except ValidationError as error:
        return message(400, "Check the highlighted fields.", field_errors(error, body, names))
    except IntegrityError:
        return message(409, "The record conflicts with existing data. Refresh and try again.")


def lock_record(request, row):
    scoped = access.records(request, type(row)).filter(pk=row.pk).values("pk")
    locked = type(row).objects.select_for_update().filter(pk=row.pk, pk__in=scoped).first()
    return locked if locked and locked.archived_at is None else None


def check_version(row, body):
    if "updated_at" in body and shapes.moment(body, "updated_at") != row.updated_at:
        return message(409, "This record has changed. Refresh it before saving again.")
    return None


def archive(request, row):
    body = {}
    if request.headers.get("Content-Length", "0") not in ("0", ""):
        body, refused = read_json(request)
        if refused:
            return refused
    try:
        with transaction.atomic():
            row = lock_record(request, row)
            if row is None:
                return not_found()
            if not access.can_archive(request, row):
                return forbidden()
            if body.keys() - {"updated_at"}:
                return bad_body("Only the previous version can be submitted with an archive.")
            conflict = check_version(row, body)
            if conflict:
                return conflict
            saved = services.archive_record(row, actor=request.user)
            return JsonResponse({"id": saved.pk, "archived_at": shapes.when(saved.archived_at)})
    except services.ArchiveConflict as error:
        return message(409, error.messages[0])
    except ValidationError as error:
        return message(400, "Check the archive request.", field_errors(error, body, {}))


def clinic_for_new_record(request, body, owner=None):
    # New records go in a clinic the person works at (admins: any clinic), not just any clinic they can see.
    clinics = access.for_request(request).home_clinics()
    if body.get("clinic_id") not in (None, ""):
        return shapes.related(body, "clinic_id", clinics)
    assigned = access.for_request(request).clinic_id
    if assigned:
        return shapes.related({"clinic_id": assigned}, "clinic_id", clinics)
    if owner and owner.clinic_id:
        return shapes.related({"clinic_id": owner.clinic_id}, "clinic_id", clinics)
    rows = list(clinics.order_by("pk")[:2])
    if len(rows) != 1:
        raise shapes.error("clinic_id", "Select the clinic responsible for this record.")
    return rows[0]


def fixed_association(body, field, identifier):
    if field not in body or (body[field] is None and identifier is None):
        return
    if shapes.as_id(body[field]) != identifier or identifier is None:
        raise shapes.error(field, "This record's association cannot be changed.")

#owners
OWNER_FIELDS = {"first_name", "last_name", "phone", "email", "address", "emergency_contact_name", "emergency_contact_phone", "notes"}
OWNER_NAMES = {"first_name": "name", "last_name": "name"}

def write_owner(request, body, row):
    shapes.refuse_unknown(body, OWNER_FIELDS | {"name", "clinic_id"})
    self_service = access.for_request(request).owner_id is not None
    if self_service and "notes" in body:
        # Owner notes are the clinic's; a pet owner edits only their own contact details (ADR-0050).
        raise shapes.error("notes", "Only your clinic can change these notes.")
    values = shapes.texts(body, OWNER_FIELDS)
    if "name" in body and not {"first_name", "last_name"} <= set(body):
        parts = shapes.text(body, "name").strip().rsplit(maxsplit=1)  # split at the last space
        if len(parts) < 2:
            raise shapes.error("name", "Enter a first and last name.")
        values.setdefault("first_name", parts[0])
        values.setdefault("last_name", parts[1])
    if row is None and not {"first_name", "last_name"} <= set(values):
        raise shapes.error("name", "Enter a first and last name.")
    if "phone" in values:
        values["phone"] = shapes.phone(values["phone"], "phone")
    if "emergency_contact_phone" in values:
        values["emergency_contact_phone"] = shapes.phone(values["emergency_contact_phone"], "emergency_contact_phone")
    if values.get("email", "").strip():
        try:
            validate_email(values["email"].strip())
        except ValidationError:
            raise shapes.error("email", "Enter a valid email address.") from None
    if row is None:
        return services.create_owner(actor=request.user, clinic=clinic_for_new_record(request, body), **values)
    fixed_association(body, "clinic_id", row.clinic_id)
    saved = services.update_owner(row, actor=request.user, **values)
    if self_service and saved.user_id == request.user.pk:
        sync_sign_in_email(request.user, saved.email)
    return saved

def sync_sign_in_email(account, email):
    """A pet owner who changes the email on their record signs in with the new one."""
    if account.email.lower() == email.lower():
        return
    if email and get_user_model().objects.exclude(pk=account.pk).filter(email__iexact=email).exists():
        raise shapes.error("email", "Another account already uses this email.")
    account.email = email
    account.save(update_fields=["email"])

def owner_response(request, pk):
    return shapes.owner_detail(request, access.records(request, Owner).get(pk=pk))

#pets
PET_FIELDS = {
    "owner_id", "clinic_id", "name", "species", "adopted", "breed", "date_of_birth",
    "is_birth_date_estimated", "age", "weight_lbs", "sex", "reproductive_status",
    "color_markings", "microchip_status", "microchip_id", "photo", "notes", "critical",
}
PET_NAMES = {"is_birth_date_estimated": "date_of_birth", "microchip_status": "microchip_id", "procedures_state": "procedures"}
HEALTH_CATEGORIES = {"allergies": "allergy", "chronic_conditions": "chronic_condition"}
CRITICAL_KEYS = {"allergies", "chronic_conditions", "procedures", "medications"}  # medications is shown, not saved

def birth_date(body, row, values):
    if "is_birth_date_estimated" in body:
        estimated = body["is_birth_date_estimated"]
        if not isinstance(estimated, bool):
            raise shapes.error("is_birth_date_estimated", "Choose whether the date is estimated.")
        values["is_birth_date_estimated"] = estimated
    if "date_of_birth" in body:
        values["date_of_birth"] = shapes.date_value(body, "date_of_birth")
    age = values.get("age")
    # Older clients sent age alone. Accept their numeric age as an estimate, and
    # retain free-text age and unknown dates from the current form.
    previous_date = row.date_of_birth if row else None
    if age and values.get("date_of_birth", previous_date) is None and "is_birth_date_estimated" not in body:
        if row is not None and shapes.shown_age(row) == age and row.is_birth_date_estimated:
            values.pop("date_of_birth", None)
        elif shapes.AGE_PATTERN.fullmatch(age):
            try:
                values["date_of_birth"] = shapes.birth_date_from_age(age, timezone.localdate())
                values["is_birth_date_estimated"] = True
            except ValueError:
                raise shapes.error("age", "Enter an age within the supported date range.") from None

def critical_values(body, row):
    """Return changes to health entries and the pet's procedure summary."""
    if "critical" not in body:
        return {}, {}
    critical = body["critical"]
    if not isinstance(critical, dict) or not set(critical) <= CRITICAL_KEYS:
        raise shapes.error("critical", "Send allergies, chronic_conditions and procedures, each as {state, text}.")
    health, procedure = {}, {}
    for key in ("allergies", "chronic_conditions", "procedures"):
        if key not in critical:
            continue
        item = critical[key]
        if not isinstance(item, dict) or item.keys() - {"state", "text"}:
            raise shapes.error(key, "Send a state and a text.")
        state = item.get("state", getattr(row, f"{key}_state", Pet.State.UNKNOWN))
        if state not in Pet.State.values:
            raise shapes.error(f"{key}_state", "Select a recording state.")
        try:
            words = shapes.text(item, "text") if "text" in item else ""
        except ValidationError as problem:
            raise shapes.error(key, problem.messages[0]) from None
        if state != Pet.State.RECORDED and words:
            raise shapes.error(key, "Use the recorded state to save finding text.")
        if key == "procedures":
            if state == Pet.State.RECORDED and "text" not in item and row is not None:
                words = row.procedures
            if state == Pet.State.RECORDED and not words:
                raise shapes.error("procedures", "Describe the recorded finding.")
            procedure.update(procedures_state=state, procedures=words)
            continue
        if state == Pet.State.RECORDED and "text" not in item and row is not None:
            names = list(row.health_entries.filter(
                category=HEALTH_CATEGORIES[key], archived_at__isnull=True,
            ).values_list("name", flat=True))
        else:
            names = [name.strip() for name in words.splitlines() if name.strip()]
        if any(len(name) > 150 for name in names):
            raise shapes.error(key, "Enter one finding per line, up to 150 characters each.")
        health[key] = (state, names)
    return health, procedure

def write_pet(request, body, row):
    shapes.refuse_unknown(body, PET_FIELDS)
    # A photo path is never taken from JSON; photos arrive only as uploads to pets/<id>/photo/.
    if body.get("photo") is not None:
        raise shapes.error("photo", "Upload the photo with the pet's photo button.")
    values = shapes.texts(body, {"name", "breed", "color_markings", "notes", "age"})
    for key in {"species", "sex", "reproductive_status", "microchip_status"} & set(body):
        values[key] = "unknown" if key != "species" and body[key] is None else shapes.choice(body, key)
    if "adopted" in body:
        adopted = body["adopted"]
        if adopted is not None and not isinstance(adopted, bool):
            raise shapes.error("adopted", "Choose whether the dog is adopted.")
        values["adopted"] = adopted
    if "weight_lbs" in body:
        values["weight_lbs"] = shapes.weight(body["weight_lbs"])
    if "microchip_id" in body:
        try:
            values["microchip_id"] = services.clean_microchip_id(body["microchip_id"])
        except ValidationError as problem:
            raise ValidationError({"microchip_id": problem.messages}) from None
    if values.get("microchip_id"):
        if body.get("microchip_status") not in (None, "", Pet.Microchip.YES):
            raise shapes.error("microchip_status", "Select Yes for a recorded microchip ID.")
        values["microchip_status"] = Pet.Microchip.YES
    birth_date(body, row, values)
    health, procedure = critical_values(body, row)
    values.update(procedure)
    owners = access.records(request, Owner)
    if row is None:
        owner = shapes.related(body, "owner_id", owners)
        pet = services.create_pet(
            primary_owner=owner, clinic=clinic_for_new_record(request, body, owner),
            name=values.pop("name", ""), species=values.pop("species", ""), actor=request.user, **values,
        )
    else:
        fixed_association(body, "clinic_id", row.clinic_id)
        pet = services.update_pet(row, actor=request.user, **values)
        if "owner_id" in body:
            owner = shapes.related(body, "owner_id", owners)
            services.link_owner(pet, owner, is_primary=True, archive_previous=True, actor=request.user)
    for key, (state, names) in health.items():
        try:
            services.set_health(pet, HEALTH_CATEGORIES[key], state, names, actor=request.user)
        except ValidationError as problem:
            raise ValidationError({key: problem.messages}) from None
    return pet

def pet_response(request, pk):
    return shapes.pet_detail(request, shapes.pet_detail_rows(request, access.records(request, Pet)).get(pk=pk))

#visits
VISIT_TEXT = services.VISIT_TEXT_FIELDS | {"reason"}
VISIT_FIELDS = VISIT_TEXT | {"pet_id", "clinic_id", "clinician_id", "brought_in_by_id", "occurred_at", "status", "entry_type"}
VISIT_NAMES = {"pet": "pet_id", "clinic": "clinic_id", "clinician": "clinician_id", "reason": "presenting_concern"}
REASON_LENGTH = 200

def first_line(value):
    return next((line.strip() for line in value.splitlines() if line.strip()), "")[:REASON_LENGTH]

def derived_reason(body, values, row):
    """with no reason key, the reason is the first non-blank line of the presenting concern. On update it
    follows the concern only while the stored reason is still the one derived from the stored concern."""
    if "reason" in body:
        return None
    if row is not None and ("presenting_concern" not in body or row.reason != first_line(row.presenting_concern)):
        return None
    reason = first_line(values.get("presenting_concern", ""))
    if not reason:
        raise shapes.error("presenting_concern", "Enter the presenting concern.")
    return reason

def visit_clinician(request, body, clinic):
    """The vet for a new visit: an active, approved veterinarian at the visit's clinic.
    A vet who leaves it out is the vet; anyone else (clinic staff, admins) must choose one."""
    vets = shapes.clinicians(request).filter(profile__clinic=clinic)
    if body.get("clinician_id") is None:
        if vets.filter(pk=request.user.pk).exists():
            return request.user
        raise shapes.error("clinician_id", "Choose the veterinarian for this visit.")
    return shapes.related(body, "clinician_id", vets)

def write_visit(request, body, row):
    shapes.refuse_unknown(body, VISIT_FIELDS)
    values = shapes.texts(body, VISIT_TEXT)
    for key in {"status", "entry_type"} & set(body):
        values[key] = shapes.choice(body, key)
    if row is None:
        values["pet"] = shapes.related(body, "pet_id", access.records(request, Pet))
        assignment = access.for_request(request)
        if not assignment.can_add_visit(values["pet"]):
            raise shapes.error("pet_id", "This pet belongs to another clinic. Visits can only be added for your clinic's patients.")
        if assignment.is_admin:
            values["clinic"] = clinic_for_new_record(request, body)
        else:
            if body.get("clinic_id") is not None:
                fixed_association(body, "clinic_id", assignment.clinic_id)
            values["clinic"] = shapes.related({"clinic_id": assignment.clinic_id}, "clinic_id", assignment.home_clinics())
        values["clinician"] = visit_clinician(request, body, values["clinic"])
        pet_id = values["pet"].pk
    else:
        fixed_association(body, "pet_id", row.pet_id)
        fixed_association(body, "clinic_id", row.clinic_id)
        fixed_association(body, "clinician_id", row.clinician_id)
        pet_id = row.pet_id
    if "brought_in_by_id" in body:
        owners = access.records(request, Owner).filter(ownerships__pet_id=pet_id, ownerships__archived_at__isnull=True)
        values["brought_in_by"] = None if body["brought_in_by_id"] is None else shapes.related(body, "brought_in_by_id", owners)
    if row is None or "occurred_at" in body:
        values["occurred_at"] = shapes.moment(body, "occurred_at")
    reason = derived_reason(body, values, row)
    if reason is not None:
        values["reason"] = reason
    return services.save_visit(actor=request.user, visit=row, **values)

def visit_response(request, pk):
    return shapes.visit_detail(request, shapes.visit_rows(access.records(request, Visit)).get(pk=pk))

#medications
MEDICATION_FIELDS = {"pet_id", "visit_id", "name", "directions", "status", "started_on", "ended_on", "catalog_id"}
MEDICATION_NAMES = {"pet": "pet_id", "visit": "visit_id"}

def write_medication(request, body, row):
    shapes.refuse_unknown(body, MEDICATION_FIELDS)
    values = shapes.texts(body, {"name", "directions"})
    if row is None:
        values.setdefault("name", "")
        values.setdefault("directions", "")
    if "status" in body:
        values["status"] = shapes.choice(body, "status")
    for key in {"started_on", "ended_on"} & set(body):
        values[key] = shapes.date_value(body, key)
    if row is None:
        values["pet"] = shapes.related(body, "pet_id", access.records(request, Pet))
        pet_id = values["pet"].pk
    else:
        fixed_association(body, "pet_id", row.pet_id)
        pet_id = row.pet_id
    if "visit_id" in body:
        visit = None
        if body["visit_id"] is not None:
            # Only a visit the person may edit (a vet: their own clinic's) can take a medication.
            visit = shapes.related(body, "visit_id", access.for_request(request).editable_visits().filter(pet_id=pet_id))
        values["visit"] = visit
    if body.get("catalog_id") not in (None, ""):
        from apps.medication_catalog.views import resolve_selection

        try:
            values["catalog_selection"] = resolve_selection(body["catalog_id"])
        except ValueError:
            raise shapes.error("name", "Search for and select the medication again.") from None
    return services.save_medication(actor=request.user, medication=row, **values)

def medication_response(request, pk):
    return shapes.medication_detail(request, access.records(request, Medication).get(pk=pk))

#clinics
def write_clinic(request, body, row):
    shapes.refuse_unknown(body, {"name", "address", "phone"})
    values = shapes.texts(body, {"name", "address", "phone"})
    if "phone" in values:
        values["phone"] = shapes.phone(values["phone"], "phone")
    return services.save_clinic(actor=request.user, clinic=row, **values)

def clinic_response(request, pk):
    return shapes.clinic_detail(request, access.records(request, Clinic).get(pk=pk))

#views
@endpoint("dashboard", "GET")
def dashboard(request):
    clinic_id = None
    if "clinic_id" in request.GET:
        clinic_id = shapes.as_id(request.GET["clinic_id"])
        # Only an admin picks another clinic's upcoming visits; vets and front desk stay on their own clinic.
        if clinic_id is None or not access.for_request(request).home_clinics().filter(pk=clinic_id).exists():
            return not_found()
    return JsonResponse(shapes.dashboard(request, clinic_id))

@endpoint("options", "GET")
def options(request):
    return JsonResponse(shapes.options(request))

@endpoint("owners", "GET", "POST")
def owners(request):
    if request.method == "POST":
        if not access.for_request(request).can_create("owners"):
            return forbidden()
        return save(request, write_owner, OWNER_NAMES, owner_response)
    rows = access.records(request, Owner).order_by("last_name", "first_name", "pk")
    return JsonResponse([{**shapes.owner_item(row), **shapes.audit_fields(request, row, "owners")} for row in rows], safe=False)

@endpoint("owners", "GET", "PATCH", "DELETE")
def owner(request, pk):
    row = find(access.records(request, Owner), pk)
    if row is None:
        return not_found()
    if request.method == "PATCH":
        return save(request, write_owner, OWNER_NAMES, owner_response, row)
    if request.method == "DELETE":
        return archive(request, row)
    return JsonResponse(shapes.owner_detail(request, row))

@endpoint("pets", "GET", "POST")
def pets(request):
    if request.method == "POST":
        return save(request, write_pet, PET_NAMES, pet_response)
    rows = shapes.with_primary_owner(request, access.records(request, Pet)).order_by("name", "pk")
    return JsonResponse([{**shapes.pet_item(row), **shapes.audit_fields(request, row, "pets")} for row in rows], safe=False)

@endpoint("pets", "GET", "PATCH", "DELETE")
def pet(request, pk):
    rows = access.records(request, Pet)
    row = find(shapes.pet_detail_rows(request, rows) if request.method == "GET" else rows, pk)
    if row is None:
        return not_found()
    if request.method == "PATCH":
        return save(request, write_pet, PET_NAMES, pet_response, row)
    if request.method == "DELETE":
        return archive(request, row)
    return JsonResponse(shapes.pet_detail(request, row))

@never_cache
@csrf_protect
def pet_photo(request, pk):
    """GET sends the photo to anyone who can open the pet. POST (one file in the form field "photo") replaces it
    and DELETE removes it, for vets, admins and the pet's own owners (ADR-0048). Both answer with the pet."""
    if request.method not in ("GET", "POST", "DELETE"):
        response = message(405, "This method is not allowed here.")
        response["Allow"] = "GET, POST, DELETE"
        return response
    if not request.user.is_authenticated:
        return message(401, "Sign in to see records.")
    if not access.can_read(request, "pets"):
        return forbidden()
    pet = find(access.records(request, Pet), pk)
    if pet is None:
        return not_found()
    if request.method == "GET":
        handle = pet_photos.open_photo(pet.photo)
        if handle is None:
            return not_found()
        response = FileResponse(handle, content_type="image/jpeg")
        response["X-Content-Type-Options"] = "nosniff"
        return response
    if not access.can_change_photo(request, pet):
        return forbidden()
    upload = None
    if request.method == "POST":
        if int(request.META.get("CONTENT_LENGTH") or 0) > pet_photos.MAX_BYTES + MAX_BODY_BYTES:
            return message(400, "Check the photo.", {"photo": [{"message": "Choose a photo of 10 MB or less."}]})
        files = request.FILES.getlist("photo")
        if len(files) != 1 or set(request.FILES) != {"photo"}:
            return message(400, "Check the photo.", {"photo": [{"message": "Choose one photo."}]})
        upload = files[0]
    try:
        pet = services.set_pet_photo(pet, upload, actor=request.user)
    except ValidationError as error:
        return message(400, "Check the photo.", field_errors(error, {}, {}))
    return JsonResponse(pet_response(request, pet.pk))

@endpoint("clinics", "GET", "POST")
def clinics(request):
    if request.method == "POST":
        return save(request, write_clinic, {}, clinic_response)
    rows = access.records(request, Clinic).order_by("name", "pk")
    return JsonResponse([shapes.clinic_detail(request, row) for row in rows], safe=False)

@endpoint("clinics", "GET", "PATCH")
def clinic(request, pk):
    row = find(access.records(request, Clinic), pk)
    if row is None:
        return not_found()
    if request.method == "PATCH":
        return save(request, write_clinic, {}, clinic_response, row)
    return JsonResponse(shapes.clinic_detail(request, row))

@endpoint("visits", "GET", "POST")
def visits(request):
    if request.method == "POST":
        assignment = access.for_request(request)
        if assignment.is_admin and not assignment.home_clinics().exists():
            return message(403, "An active clinic is required to create a visit.")
        return save(request, write_visit, VISIT_NAMES, visit_response)
    rows = shapes.visit_rows(access.records(request, Visit)).order_by("-occurred_at", "-pk")
    return JsonResponse([{**shapes.visit_item(row), **shapes.audit_fields(request, row, "visits")} for row in rows], safe=False)

@endpoint("visits", "GET", "PATCH", "DELETE")
def visit(request, pk):
    row = find(shapes.visit_rows(access.records(request, Visit)), pk)
    if row is None:
        return not_found()
    if request.method == "PATCH":
        return save(request, write_visit, VISIT_NAMES, visit_response, row)
    if request.method == "DELETE":
        return archive(request, row)
    return JsonResponse(shapes.visit_detail(request, row))

@endpoint("medications", "GET", "POST")
def medications(request):
    if request.method == "POST":
        return save(request, write_medication, MEDICATION_NAMES, medication_response)
    rows = access.records(request, Medication)
    if "pet_id" in request.GET:
        pet_id = shapes.as_id(request.GET["pet_id"])
        if pet_id is None:
            return message(400, "Select a valid pet.", {"pet_id": [{"message": "Select a valid pet."}]})
        if not access.records(request, Pet).filter(pk=pet_id).exists():
            return not_found()
        rows = rows.filter(pet_id=pet_id)
    return JsonResponse([shapes.medication_detail(request, row) for row in rows.order_by("name", "pk")], safe=False)

@endpoint("medications", "GET", "PATCH", "DELETE")
def medication(request, pk):
    row = find(access.records(request, Medication), pk)
    if row is None:
        return not_found()
    if request.method == "PATCH":
        return save(request, write_medication, MEDICATION_NAMES, medication_response, row)
    if request.method == "DELETE":
        return archive(request, row)
    return JsonResponse(shapes.medication_detail(request, row))
