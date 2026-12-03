"""JSON endpoints the React pages call to read and save records
Access questions go to access.py, the JSON shapes come from frontend_records.py, and every write goes
through services.py with the signed-in account as the actor.
"""
import functools
import json
import re
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from . import access, services
from . import frontend_records as shapes
from .models import Clinic, Medication, Owner, Pet, Visit

MAX_BODY_BYTES = 100_000

#responses
def message(status, text, errors=None):
    data = {"message": text}
    if errors is not None:
        data["errors"] = errors
    return JsonResponse(data, status=status)

def bad_body(text):
    return message(400, text, {"__all__": [{"message": text}]})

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
                return message(403, "This account is not allowed to do that.")
            return view(request, *args, **kwargs)
        return never_cache(csrf_protect(checked))
    return wrap

def find(rows, pk):
    """The row with this id among `rows`, or None."""
    return rows.filter(pk=pk).first() if pk <= shapes.BIGINT_MAX else None

#reading the request
def refuse_constant(name):
    raise ValueError(f"{name} is not a number")  # json.loads would otherwise accept NaN and Infinity

def read_json(request):
    """The body as a dict and None, or None and a 400 response."""
    try:
        too_big = int(request.META.get("CONTENT_LENGTH") or 0) > MAX_BODY_BYTES or len(request.body) > MAX_BODY_BYTES
    except ValueError:
        too_big = True
    if too_big:
        return None, bad_body(f"The request is larger than {MAX_BODY_BYTES} bytes.")
    try:
        data = json.loads(request.body, parse_constant=refuse_constant)
    except ValueError:  # includes bad JSON and bytes that are not UTF-8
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
                row = type(row).objects.select_for_update().get(pk=row.pk)
            saved = writer(request, body, row)
    except ValidationError as error:
        return message(400, "Check the highlighted fields.", field_errors(error, body, names))
    return JsonResponse(respond(request, saved.pk), status=201 if row is None else 200)

#owners
OWNER_FIELDS = {"first_name", "last_name", "phone", "email", "address", "emergency_contact_name", "emergency_contact_phone", "notes"}
OWNER_NAMES = {"first_name": "name", "last_name": "name"}

def write_owner(request, body, row):
    shapes.refuse_unknown(body, OWNER_FIELDS | {"name"})
    values = shapes.texts(body, OWNER_FIELDS)
    if "name" in body and not {"first_name", "last_name"} <= set(body):
        parts = shapes.text(body, "name").strip().rsplit(maxsplit=1)  # split at the last space
        if len(parts) < 2:
            raise shapes.error("name", "Enter a first and last name.")
        values.setdefault("first_name", parts[0])
        values.setdefault("last_name", parts[1])
    if row is None and not {"first_name", "last_name"} <= set(values):
        raise shapes.error("name", "Enter a first and last name.")
    if row is None or "phone" in values:
        values["phone"] = shapes.phone(values.get("phone", ""), "phone")
        if not values["phone"]:
            raise shapes.error("phone", "Enter a phone number.")
    if "emergency_contact_phone" in values:
        values["emergency_contact_phone"] = shapes.phone(values["emergency_contact_phone"], "emergency_contact_phone")
    if values.get("email", "").strip():
        try:
            validate_email(values["email"].strip())
        except ValidationError:
            raise shapes.error("email", "Enter a valid email address.") from None
    if row is None:
        return services.create_owner(actor=request.user, **values)
    return services.update_owner(row, actor=request.user, **values)

def owner_response(request, pk):
    return shapes.owner_detail(request, Owner.objects.get(pk=pk))

#pets
PET_FIELDS = {"owner_id", "name", "species", "breed", "date_of_birth", "age", "weight_lbs", "sex", "color_markings", "microchip_id", "photo", "notes", "critical"}
PET_NAMES = {"is_birth_date_estimated": "date_of_birth", "microchip_status": "microchip_id", "procedures_state": "procedures"}
HEALTH_CATEGORIES = {"allergies": "allergy", "chronic_conditions": "chronic_condition"}
CRITICAL_KEYS = {"allergies", "chronic_conditions", "procedures", "medications"}  # medications is shown, not saved

def birth_date(body, row):
    """an exact date_of_birth, or an age that gives an estimated one."""
    today = timezone.localdate()
    if body.get("date_of_birth") is not None:
        born = shapes.date_value(body, "date_of_birth")
        if born > today:
            raise shapes.error("date_of_birth", "Date of birth can't be in the future.")
        return {"date_of_birth": born, "is_birth_date_estimated": False}
    age = body.get("age")
    if age is None:
        raise shapes.error("date_of_birth", "Enter a date of birth or an age.")
    if not isinstance(age, str):
        raise shapes.error("age", "Enter an age such as 3 years, 5 months or 2 weeks.")
    if row is not None and shapes.shown_age(row) == " ".join(age.split()).lower():
        return {}  # the age the detail shows: keep the stored estimate
    try:
        return {"date_of_birth": shapes.birth_date_from_age(age, today), "is_birth_date_estimated": True}
    except ValueError:
        raise shapes.error("age", "Enter an age such as 3 years, 5 months or 2 weeks.") from None

def critical_values(body, row):
    """({key: (state, names)} for set_health, procedures state or None)."""
    if "critical" not in body:
        return {}, None
    critical = body["critical"]
    if not isinstance(critical, dict) or not set(critical) <= CRITICAL_KEYS:
        raise shapes.error("critical", "Send allergies, chronic_conditions and procedures, each as {state, text}.")
    health, procedures_state = {}, None
    for key in ("allergies", "chronic_conditions", "procedures"):
        if key not in critical:
            continue
        item = critical[key]
        if (not isinstance(item, dict) or not set(item) <= {"state", "text"} or not isinstance(item.get("state"), str)
                or not isinstance(item.get("text"), (str, type(None)))):
            raise shapes.error(key, "Send a state and a text.")
        words = (item.get("text") or "").strip()
        if key != "procedures":
            health[key] = (item["state"], [name.strip() for name in re.split(r"[,\n]", words) if name.strip()])
            continue
        shown = None
        if row is not None:
            shown = shapes.procedures_text(Visit.objects.filter(pet=row, archived_at__isnull=True).order_by("-occurred_at", "-pk"))
        if words and words != shown:
            raise shapes.error("procedures", "Add a procedure as a visit entry on the timeline.")
        procedures_state = item["state"]
    return health, procedures_state

def write_pet(request, body, row):
    shapes.refuse_unknown(body, PET_FIELDS)
    if body.get("photo") is not None:
        raise shapes.error("photo", "Photo upload is not available yet.")
    values = shapes.texts(body, {"name", "breed", "color_markings", "notes"})
    for key in {"species", "sex"} & set(body):
        values[key] = "unknown" if key == "sex" and body[key] is None else shapes.choice(body, key)
    if "weight_lbs" in body:
        values["weight_lbs"] = shapes.weight(body["weight_lbs"])
    if "microchip_id" in body:
        try:
            values["microchip_id"] = services.clean_microchip_id(body["microchip_id"])
        except ValidationError as problem:
            raise ValidationError({"microchip_id": problem.messages}) from None
    if row is None or {"date_of_birth", "age"} & set(body):
        values.update(birth_date(body, row))
    health, procedures_state = critical_values(body, row)
    if procedures_state is not None:
        values["procedures_state"] = procedures_state
    if row is None:
        owner = shapes.related(body, "owner_id", Owner.objects.filter(archived_at__isnull=True))
        if values.get("microchip_id"):
            values["microchip_status"] = Pet.Microchip.YES
        else:
            values.pop("microchip_id", None)
        pet = services.create_pet(primary_owner=owner, name=values.pop("name", ""), species=values.pop("species", ""), date_of_birth=values.pop("date_of_birth"), actor=request.user, **values)
    else:
        primary = set(row.ownerships.filter(is_primary=True).values_list("owner_id", flat=True))
        if "owner_id" in body and shapes.as_id(body["owner_id"]) not in primary:
            raise shapes.error("owner_id", "Changing the primary owner is not available yet.")
        pet = services.update_pet(row, actor=request.user, **values)
    for key, (state, names) in health.items():
        try:
            services.set_health(pet, HEALTH_CATEGORIES[key], state, names, actor=request.user)
        except ValidationError as problem:
            raise ValidationError({key: problem.messages}) from None
    return pet

def pet_response(request, pk):
    return shapes.pet_detail(request, shapes.pet_detail_rows(Pet.objects.all()).get(pk=pk))

#visits
VISIT_TEXT = {"reason", "presenting_concern", "examination_findings", "diagnostic_results", "assessment", "treatment", "follow_up", "notes"}
VISIT_FIELDS = VISIT_TEXT | {"pet_id", "clinic_id", "clinician_id", "occurred_at", "status", "entry_type"}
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

def write_visit(request, body, row):
    shapes.refuse_unknown(body, VISIT_FIELDS)
    values = shapes.texts(body, VISIT_TEXT)
    for key in {"status", "entry_type"} & set(body):
        values[key] = shapes.choice(body, key)
    if row is None or "pet_id" in body:
        pet = shapes.related(body, "pet_id", Pet.objects.filter(archived_at__isnull=True), row.pet if row else None)
        if row is not None and pet.pk != row.pet_id:
            raise shapes.error("pet_id", "A visit can't be moved to a different pet.")
        values["pet"] = pet
    if row is None or "clinic_id" in body:
        values["clinic"] = shapes.related(body, "clinic_id", Clinic.objects.filter(archived_at__isnull=True), row.clinic if row else None)
    if "clinician_id" in body:
        values["clinician"] = None if body["clinician_id"] is None else shapes.related(body, "clinician_id", shapes.clinicians(), row.clinician if row else None)
    if row is None or "occurred_at" in body:
        values["occurred_at"] = shapes.moment(body, "occurred_at")
    reason = derived_reason(body, values, row)
    if reason is not None:
        values["reason"] = reason
    return services.save_visit(actor=request.user, visit=row, **values)

def visit_response(request, pk):
    return shapes.visit_detail(request, shapes.visit_rows(Visit.objects.all()).get(pk=pk))

#medications
MEDICATION_FIELDS = {"pet_id", "visit_id", "name", "directions", "status", "started_on", "ended_on"}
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
    pet = row.pet if row else None
    if row is None or "pet_id" in body:
        pet = shapes.related(body, "pet_id", Pet.objects.filter(archived_at__isnull=True), pet)
        if row is not None and pet.pk != row.pet_id:
            raise shapes.error("pet_id", "A medication can't be moved to a different pet.")
        values["pet"] = pet
    if "visit_id" in body:
        visit = None
        if body["visit_id"] is not None:
            visit = shapes.related(body, "visit_id", Visit.objects.filter(archived_at__isnull=True), row.visit if row else None)
            if visit.pet_id != pet.pk:
                raise shapes.error("visit_id", "That visit belongs to a different pet.")
        values["visit"] = visit
    return services.save_medication(actor=request.user, medication=row, **values)

def medication_response(request, pk):
    return shapes.medication_detail(request, Medication.objects.get(pk=pk))

#clinics
def write_clinic(request, body, row):
    shapes.refuse_unknown(body, {"name", "address", "phone"})
    values = shapes.texts(body, {"name", "address", "phone"})
    if "phone" in values:
        values["phone"] = shapes.phone(values["phone"], "phone")
    return services.save_clinic(actor=request.user, clinic=row, **values)

def clinic_response(request, pk):
    return shapes.clinic_detail(request, Clinic.objects.get(pk=pk))

#views
@endpoint("dashboard", "GET")
def dashboard(request):
    return JsonResponse(shapes.dashboard(request))

@endpoint("options", "GET")
def options(request):
    return JsonResponse(shapes.options(request))

@endpoint("owners", "GET", "POST")
def owners(request):
    if request.method == "POST":
        return save(request, write_owner, OWNER_NAMES, owner_response)
    rows = access.records(request, Owner).order_by("last_name", "first_name", "pk")
    return JsonResponse([shapes.owner_item(row) for row in rows], safe=False)

@endpoint("owners", "GET", "PATCH")
def owner(request, pk):
    row = find(access.records(request, Owner), pk)
    if row is None:
        return not_found()
    if request.method == "PATCH":
        return save(request, write_owner, OWNER_NAMES, owner_response, row)
    return JsonResponse(shapes.owner_detail(request, row))

@endpoint("pets", "GET", "POST")
def pets(request):
    if request.method == "POST":
        return save(request, write_pet, PET_NAMES, pet_response)
    rows = shapes.with_primary_owner(access.records(request, Pet)).order_by("name", "pk")
    return JsonResponse([shapes.pet_item(row) for row in rows], safe=False)

@endpoint("pets", "GET", "PATCH")
def pet(request, pk):
    if request.method == "PATCH":
        row = find(access.records(request, Pet), pk)
        return save(request, write_pet, PET_NAMES, pet_response, row) if row else not_found()
    row = find(shapes.pet_detail_rows(access.records(request, Pet)), pk)
    return JsonResponse(shapes.pet_detail(request, row)) if row else not_found()

@endpoint("clinics", "GET")
def clinics(request):
    rows = access.records(request, Clinic).order_by("name", "pk")
    return JsonResponse([shapes.clinic_item(row) for row in rows], safe=False)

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
        return save(request, write_visit, VISIT_NAMES, visit_response)
    rows = shapes.visit_rows(access.records(request, Visit)).order_by("-occurred_at", "-pk")
    return JsonResponse([shapes.visit_item(row) for row in rows], safe=False)

@endpoint("visits", "GET", "PATCH")
def visit(request, pk):
    row = find(shapes.visit_rows(access.records(request, Visit)), pk)
    if row is None:
        return not_found()
    if request.method == "PATCH":
        return save(request, write_visit, VISIT_NAMES, visit_response, row)
    return JsonResponse(shapes.visit_detail(request, row))

@endpoint("medications", "POST")
def medications(request):
    return save(request, write_medication, MEDICATION_NAMES, medication_response)

@endpoint("medications", "GET", "PATCH")
def medication(request, pk):
    row = find(access.records(request, Medication), pk)
    if row is None:
        return not_found()
    if request.method == "PATCH":
        return save(request, write_medication, MEDICATION_NAMES, medication_response, row)
    return JsonResponse(shapes.medication_detail(request, row))