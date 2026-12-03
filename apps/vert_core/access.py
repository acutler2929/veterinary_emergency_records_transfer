"""Who may read and write which records through the JSON endpoints
Views ask this module; they never test roles themselves. "Approved" means profile.approved_at is set.
"""
from .models import Clinic, Medication, Owner, Pet, PetOwnership, Visit
from .roles import ROLES, get_role
# Access levels, from most to least.
FULL = "full"  # superuser or approved admin
STAFF = "staff"  # approved veterinarian or clinic_staff
UNAPPROVED = "unapproved"  # veterinarian or clinic_staff not yet approved
PET_OWNER = "pet_owner"
NONE = "none"  # signed out, no profile, blank or unknown role
# "Admin role but not approved" is treated as unapproved staff until Gage confirms (05-endpoints.md section 3).
# To change the rule, set this to FULL or STAFF.
UNAPPROVED_ADMIN = UNAPPROVED

RESOURCES = ("owners", "pets", "clinics", "visits", "medications")
WRITES = {
    FULL: {"owners", "pets", "visits", "medications", "clinics"},
    STAFF: {"owners", "pets", "visits", "medications"},
    UNAPPROVED: {"owners"},
}

def role_name(request):
    current = get_role(request)
    return next((name for name, known in ROLES.items() if known is current), None)

def level(request):
    user = request.user
    if not user.is_authenticated:
        return NONE
    if user.is_superuser:
        return FULL
    role = role_name(request)
    if role == "pet_owner":
        return PET_OWNER
    if role not in ("admin", "veterinarian", "clinic_staff"):
        return NONE
    approved = user.profile.approved_at is not None
    if role == "admin":
        return FULL if approved else UNAPPROVED_ADMIN
    return STAFF if approved else UNAPPROVED

def can_read(request, resource):
    """resource is "dashboard", "options" or one of RESOURCES."""
    kind = level(request)
    if kind == NONE:
        return request.user.is_authenticated and resource == "dashboard"
    if kind == PET_OWNER:
        return resource != "options"
    return True

def can_write(request, resource):
    return resource in WRITES.get(level(request), set())

def permissions(request):
    """The `permissions` object of the session response; empty when signed out."""
    if not request.user.is_authenticated:
        return {}
    result = {f"{name}_create": can_write(request, name) for name in ("owners", "pets", "visits", "medications")}
    result.update(clinics_create=False, audit_read=False)  # clinics are added in admin; audit is a later task
    return result

def records(request, model):
    """The non-archived rows of `model` (Owner, Pet, Clinic, Visit or Medication) this account may read."""
    rows = model.objects.filter(archived_at__isnull=True)
    kind = level(request)
    if kind == NONE:
        return rows.none()
    if kind != PET_OWNER or model is Clinic:
        return rows
    # A pet owner sees the Owner row linked to their account, that row's pets, and those pets' records.
    if model is Owner:
        return rows.filter(user=request.user)
    linked = PetOwnership.objects.filter(owner__user=request.user, owner__archived_at__isnull=True)
    pets = Pet.objects.filter(archived_at__isnull=True, pk__in=linked.values("pet_id"))
    if model is Pet:
        return rows.filter(pk__in=pets.values("pk"))
    if model in (Visit, Medication):
        return rows.filter(pet__in=pets)
    raise ValueError(f"No access rule for {model.__name__}.")