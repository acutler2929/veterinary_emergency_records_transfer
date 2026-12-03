from dataclasses import dataclass

from django.db.models import F, Q
from django.utils import timezone

from .models import Clinic, Medication, Owner, Pet, ProfileRole, Visit


RESOURCES = {
    Clinic: "clinics", Medication: "medications", Owner: "owners", Pet: "pets", Visit: "visits",
}


@dataclass(frozen=True)
class Access:
    role: str | None = None
    clinic_id: int | None = None
    owner_id: int | None = None

    @property
    def is_admin(self):
        return self.role == ProfileRole.ADMIN

    @property
    def can_read(self):
        return self.role is not None

    @property
    def can_write(self):
        return self.is_admin or self.clinic_id is not None

    @property
    def permissions(self):
        if not self.can_read:
            return {}
        permissions = {"dashboard_read": True}
        for resource in ("owners", "pets", "visits", "medications", "clinics"):
            can_read = resource != "clinics" or self.can_write
            can_write = self.is_admin if resource == "clinics" else self.can_write
            permissions[f"{resource}_read"] = can_read
            permissions[f"{resource}_create"] = can_write
            permissions[f"{resource}_edit"] = can_write
        return permissions

    def clinics(self):
        clinics = Clinic.objects.filter(archived_at__isnull=True)
        if self.is_admin:
            return clinics
        return clinics.filter(pk=self.clinic_id) if self.clinic_id is not None else clinics.none()

    def owners(self):
        owners = Owner.objects.filter(archived_at__isnull=True)
        if self.is_admin:
            return owners
        if self.clinic_id is not None:
            return owners.filter(clinic_id=self.clinic_id)
        return owners.filter(pk=self.owner_id) if self.owner_id is not None else owners.none()

    def pets(self):
        pets = Pet.objects.filter(archived_at__isnull=True)
        if self.is_admin:
            return pets
        if self.clinic_id is not None:
            return pets.filter(clinic_id=self.clinic_id)
        if self.owner_id is not None:
            return pets.filter(ownerships__owner_id=self.owner_id, ownerships__archived_at__isnull=True)
        return pets.none()

    def visits(self):
        visits = Visit.objects.filter(archived_at__isnull=True, pet__in=self.pets())
        return visits.filter(clinic_id=self.clinic_id) if self.clinic_id is not None else visits

    def medications(self):
        medications = Medication.objects.filter(archived_at__isnull=True, pet__in=self.pets()).filter(
            Q(visit__isnull=True) | Q(visit__pet_id=F("pet_id"), visit__archived_at__isnull=True),
        )
        if self.clinic_id is not None:
            medications = medications.filter(Q(visit__isnull=True) | Q(visit__clinic_id=self.clinic_id))
        return medications


def get_access(user):
    if not user.is_authenticated or not user.is_active:
        return Access()
    if user.is_superuser:
        return Access(role=ProfileRole.ADMIN)

    profile = getattr(user, "profile", None)
    if not profile or not profile.approved_at or profile.approved_at > timezone.now():
        return Access()

    if profile.role == ProfileRole.ADMIN:
        return Access(role=profile.role)
    if profile.role in (ProfileRole.VETERINARIAN, ProfileRole.CLINIC_STAFF):
        if profile.clinic_id is not None and profile.clinic.archived_at is None:
            return Access(role=profile.role, clinic_id=profile.clinic_id)
    if profile.role == ProfileRole.PET_OWNER:
        owner = getattr(user, "owner_record", None)
        if owner is not None and owner.archived_at is None:
            return Access(role=profile.role, owner_id=owner.pk)
    return Access()


def for_request(request):
    if not hasattr(request, "_vert_access"):
        request._vert_access = get_access(request.user)
    return request._vert_access


def role_name(request):
    return for_request(request).role


def permissions(request):
    return for_request(request).permissions


def can_read(request, resource):
    return for_request(request).can_read


def can_write(request, resource):
    access = for_request(request)
    return access.is_admin if resource == "clinics" else access.can_write


def records(request, model):
    return getattr(for_request(request), RESOURCES[model])()
