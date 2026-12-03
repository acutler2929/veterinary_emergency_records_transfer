import json
from functools import wraps

from django.core.exceptions import RequestDataTooBig, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import OuterRef, Subquery
from django.db.models.functions import Coalesce, Greatest
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from .models import HealthState, Medication, Pet, PetOwnership, Visit
from .record_changes import (
    RecordError, archive_record, check_version, clinicians, integer_identifier, lock_record,
    save_clinic, save_medication, save_owner, save_pet, save_visit,
)
from .record_payloads import (
    account_name, clinic_data, medication_data, owner_data, owner_summary, pet_data,
    pet_summary, visit_data, with_owners, with_visit_details,
)
from .roles import get_access


RECENT_RECORD_LIMIT = 5
MAX_JSON_BYTES = 64 * 1024
RECORDS = {
    "owners": (owner_data, save_owner, ("last_name", "first_name", "pk")),
    "pets": (pet_data, save_pet, ("name", "pk")),
    "clinics": (clinic_data, save_clinic, ("name", "pk")),
    "visits": (visit_data, save_visit, ("-occurred_at", "-pk")),
    "medications": (medication_data, save_medication, ("name", "pk")),
}


def record_response(view):
    @never_cache
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"message": "Sign in to see records."}, status=401)
        access = get_access(request.user)
        if not access.can_read:
            return JsonResponse({"message": "Your account has no approved record access."}, status=403)
        try:
            return view(request, access, *args, **kwargs)
        except RecordError as error:
            payload = {"message": str(error)}
            if error.errors:
                payload["errors"] = error.errors
            return JsonResponse(payload, status=error.status)
        except ValidationError as error:
            messages = error.message_dict if hasattr(error, "message_dict") else {}
            # Give field-specific feedback without returning database constraint names.
            if "__all__" in messages:
                messages["__all__"] = ["Check the record's field values and relationships."]
            return JsonResponse({
                "message": "Check the supplied field values and relationships.",
                "errors": messages,
            }, status=400)
        except IntegrityError:
            return JsonResponse({
                "message": "The record conflicts with existing data. Refresh and try again.",
            }, status=409)
    return wrapped


def json_body(request):
    if request.content_type != "application/json":
        raise RecordError("Send a JSON object.", status=415)
    try:
        body = request.body
    except RequestDataTooBig:
        raise RecordError("Request is too large.", status=413) from None
    if len(body) > MAX_JSON_BYTES:
        raise RecordError("Request is too large.", status=413)
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        raise RecordError("Send a valid JSON object.") from None
    if not isinstance(data, dict):
        raise RecordError("Send a valid JSON object.")
    return data


def scope(access, resource):
    return getattr(access, resource)()


def related_rows(rows, resource, access):
    if resource == "pets":
        return with_owners(rows, access)
    if resource == "visits":
        return with_visit_details(rows)
    return rows


def require_write(access, resource):
    allowed = access.is_admin if resource == "clinics" else access.can_write
    if not allowed:
        raise RecordError("Your account cannot change these records.", status=403)


def fetch_record(rows, record_id):
    record = rows.filter(pk=record_id).first()
    if not record:
        raise RecordError("The requested record was not found.", status=404)
    return record


def filter_medications(rows, request, access):
    pet_id = request.GET.get("pet_id")
    if pet_id is None:
        return rows
    identifier = integer_identifier(pet_id, "pet_id")
    fetch_record(access.pets(), identifier)
    return rows.filter(pet_id=identifier)


@require_http_methods(["GET", "POST"])
@record_response
def collection(request, access, resource):
    serialize, save, ordering = RECORDS[resource]
    rows = scope(access, resource)
    if request.method == "GET":
        if resource == "medications":
            rows = filter_medications(rows, request, access)
        rows = related_rows(rows, resource, access).order_by(*ordering)
        return JsonResponse([serialize(record, access) for record in rows], safe=False)

    require_write(access, resource)
    data = json_body(request)
    with transaction.atomic():
        record = rows.model()
        save(record, data, access, request.user)
        saved = fetch_record(related_rows(scope(access, resource), resource, access), record.pk)
        return JsonResponse(serialize(saved, access, detail=True), status=201)


def require_archive_safe(resource, record):
    if resource == "clinics":
        raise RecordError("Clinics cannot be archived through this API.", status=405)
    if resource == "owners" and PetOwnership.objects.filter(
        owner=record, archived_at__isnull=True, pet__archived_at__isnull=True,
    ).exists():
        raise RecordError("Reassign or archive this owner's active pets first.", status=409)
    if resource == "visits" and Medication.objects.filter(visit=record, archived_at__isnull=True).exists():
        raise RecordError("Update or archive this visit's associated medications first.", status=409)


@require_http_methods(["GET", "PATCH", "DELETE"])
@record_response
def detail(request, access, resource, record_id):
    serialize, save, _ = RECORDS[resource]
    if not 0 < record_id < 2**63:
        raise RecordError("The requested record was not found.", status=404)
    rows = scope(access, resource)
    if request.method == "GET":
        record = fetch_record(related_rows(rows, resource, access), record_id)
        return JsonResponse(serialize(record, access, detail=True))

    require_write(access, resource)
    has_body = request.headers.get("Content-Length", "0") not in ("0", "")
    data = json_body(request) if request.method == "PATCH" or has_body else {}
    with transaction.atomic():
        record = lock_record(rows, record_id)
        if not record or record.archived_at:
            raise RecordError("The requested record was not found.", status=404)
        check_version(record, data)
        if request.method == "DELETE":
            require_archive_safe(resource, record)
            archive_record(record, request.user)
            return JsonResponse({"id": record.pk, "archived_at": record.archived_at})
        save(record, data, access, request.user)
        saved = fetch_record(related_rows(scope(access, resource), resource, access), record.pk)
        return JsonResponse(serialize(saved, access, detail=True))


@require_GET
@record_response
def dashboard(request, access):
    now = timezone.now()
    patients = list(with_owners(access.pets(), access).order_by("name", "pk"))
    visits = access.visits()
    last_visit = visits.filter(
        pet_id=OuterRef("pk"), occurred_at__lte=now,
    ).exclude(status__in=[Visit.Status.SCHEDULED, Visit.Status.CANCELLED]).order_by("-updated_at")
    last_medication = access.medications().filter(pet_id=OuterRef("pk")).order_by("-updated_at")
    recent_updates = access.pets().annotate(
        last_visit_id=Subquery(last_visit.values("pk")[:1]),
        last_visit_at=Subquery(last_visit.values("updated_at")[:1]),
        last_visit_label=Subquery(last_visit.values("reason")[:1]),
        last_visit_date=Subquery(last_visit.values("occurred_at")[:1]),
        last_medication_id=Subquery(last_medication.values("pk")[:1]),
        last_medication_at=Subquery(last_medication.values("updated_at")[:1]),
        last_medication_label=Subquery(last_medication.values("name")[:1]),
        last_medication_date=Subquery(last_medication.values("started_on")[:1]),
    ).annotate(last_record_at=Greatest(
        "updated_at",
        Coalesce("last_visit_at", "updated_at"),
        Coalesce("last_medication_at", "updated_at"),
    )).order_by("-last_record_at", "-pk")[:RECENT_RECORD_LIMIT]
    patient_summaries = {pet.pk: pet_summary(pet) for pet in patients}
    upcoming = with_visit_details(visits.filter(
        occurred_at__gte=now, status=Visit.Status.SCHEDULED,
    )).order_by("occurred_at", "pk")
    return JsonResponse({
        "patients": list(patient_summaries.values()),
        "recent_records": [
            latest_update(patient_summaries[pet.pk], pet)
            for pet in recent_updates if pet.pk in patient_summaries
        ],
        "upcoming_visits": [visit_data(visit, access) for visit in upcoming],
        "owners": [
            owner_summary(owner) for owner in access.owners().order_by("last_name", "first_name", "pk")
        ],
    })


def latest_update(summary, pet):
    kind, record_id, label = "pet", pet.pk, pet.name
    activity = None
    activity_updated = None
    if pet.last_medication_at and (not pet.last_visit_at or pet.last_medication_at >= pet.last_visit_at):
        activity = {
            "type": "medication",
            "id": pet.last_medication_id,
            "name": pet.last_medication_label,
            "date": pet.last_medication_date or pet.last_medication_at,
        }
        activity_updated = pet.last_medication_at
    elif pet.last_visit_at:
        activity = {
            "type": "visit", "id": pet.last_visit_id, "name": pet.last_visit_label, "date": pet.last_visit_date,
        }
        activity_updated = pet.last_visit_at
    if activity and pet.last_record_at == activity_updated:
        kind, record_id, label = activity["type"], activity["id"], activity["name"]
    return {
        **summary,
        "record_kind": kind,
        "record_id": record_id,
        "record_label": label,
        "last_record_at": pet.last_record_at,
        "latest_clinical_activity": activity,
    }


def choices(enum):
    return [{"value": value, "label": label} for value, label in enum.choices]


@require_GET
@record_response
def options(request, access):
    return JsonResponse({
        "owners": [
            owner_summary(owner) for owner in access.owners().order_by("last_name", "first_name", "pk")
        ],
        "pets": [pet_summary(pet) for pet in with_owners(access.pets(), access).order_by("name", "pk")],
        "clinics": list(access.clinics().order_by("name", "pk").values("id", "name")),
        "clinicians": [
            {"id": user.pk, "name": account_name(user), "clinic_id": user.profile.clinic_id}
            for user in clinicians(access).select_related("profile").order_by("first_name", "last_name", "pk")
        ] if access.can_write else [],
        "visits": [
            {"id": visit.pk, "name": f"{visit.pet.name} · {visit.reason}", "pet_id": visit.pet_id}
            for visit in access.visits().select_related("pet").order_by("-occurred_at", "-pk")
        ],
        "species": choices(Pet.Species),
        "sex": choices(Pet.Sex),
        "reproductive_statuses": choices(Pet.Reproductive),
        "microchip_statuses": choices(Pet.Microchip),
        "health_states": choices(HealthState),
        "entry_types": choices(Visit.EntryType),
        "visit_statuses": choices(Visit.Status),
        "medication_statuses": choices(Medication.Status),
    })
