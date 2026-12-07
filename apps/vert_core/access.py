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
    def is_vet(self):
        return self.role == ProfileRole.VETERINARIAN and self.clinic_id is not None

    @property
    def is_front_desk(self):
        return self.role == ProfileRole.CLINIC_STAFF and self.clinic_id is not None

    @property
    def sees_everything(self):
        """Admins, vets and front-desk staff can look up records from every clinic."""
        return self.is_admin or self.clinic_id is not None

    @property
    def can_read(self):
        return self.role is not None

    @property
    def can_write(self):
        return self.is_admin or self.clinic_id is not None

    def can_write_resource(self, resource):
        """Admins edit everything; vets edit everything but clinics; front desk edits only owners;
        a pet owner edits only their own contact details (ADR-0050)."""
        if self.is_admin:
            return True
        if resource == "clinics":
            return False
        if self.is_vet:
            return True
        if self.is_front_desk:
            return resource == "owners"
        return self.owner_id is not None and resource == "owners"

    def can_create(self, resource):
        """Who may add new records: as can_write_resource, except that a pet owner adds nothing."""
        return self.can_write_resource(resource) and self.owner_id is None

    @property
    def permissions(self):
        if not self.can_read:
            return {}
        permissions = {"dashboard_read": True}
        for resource in ("owners", "pets", "visits", "medications", "clinics"):
            can_read = resource != "clinics" or self.can_write
            can_write = self.can_write_resource(resource)
            permissions[f"{resource}_read"] = can_read
            permissions[f"{resource}_create"] = self.can_create(resource)
            permissions[f"{resource}_edit"] = can_write
        return permissions

    def clinics(self):
        """Clinics this person can look up: every clinic for admins, vets and front desk."""
        clinics = Clinic.objects.filter(archived_at__isnull=True)
        return clinics if self.sees_everything else clinics.none()

    def home_clinics(self):
        """Clinics this person can create records in: all for admins, otherwise only their own."""
        clinics = Clinic.objects.filter(archived_at__isnull=True)
        if self.is_admin:
            return clinics
        return clinics.filter(pk=self.clinic_id) if self.clinic_id is not None else clinics.none()

    def owners(self):
        owners = Owner.objects.filter(archived_at__isnull=True)
        if self.sees_everything:
            return owners
        return owners.filter(pk=self.owner_id) if self.owner_id is not None else owners.none()

    def pets(self):
        pets = Pet.objects.filter(archived_at__isnull=True)
        if self.sees_everything:
            return pets
        if self.owner_id is not None:
            return pets.filter(ownerships__owner_id=self.owner_id, ownerships__archived_at__isnull=True)
        return pets.none()

    def visits(self):
        return Visit.objects.filter(archived_at__isnull=True, pet__in=self.pets())

    def medications(self):
        return Medication.objects.filter(archived_at__isnull=True, pet__in=self.pets()).filter(
            Q(visit__isnull=True) | Q(visit__pet_id=F("pet_id"), visit__archived_at__isnull=True),
        ).select_related("visit", "pet")

    def editable_visits(self):
        """Visits this person may change or attach medications to: a vet only their own clinic's."""
        if self.is_admin:
            return self.visits()
        if self.is_vet:
            return self.visits().filter(clinic_id=self.clinic_id)
        return Visit.objects.none()

    # One record at a time. These read fields already on the row, so lists do not query per row.
    def record_clinic_id(self, record):
        """The clinic a record belongs to. A medication belongs to its visit's clinic, or else its pet's."""
        if isinstance(record, Medication):
            return record.visit.clinic_id if record.visit_id else record.pet.clinic_id
        if isinstance(record, Clinic):
            return record.pk
        return record.clinic_id

    def can_edit(self, record):
        resource = RESOURCES[type(record)]
        if not self.can_write_resource(resource):
            return False
        if self.is_admin:
            return True
        if self.owner_id is not None:
            return isinstance(record, Owner) and record.pk == self.owner_id
        if isinstance(record, Visit):
            return record.clinic_id == self.clinic_id
        if isinstance(record, Medication) and record.visit_id:
            return record.visit.clinic_id == self.clinic_id
        return True

    def can_add_visit(self, pet):
        """A visit is always at the pet's own clinic, so vets add visits only for their clinic's pets."""
        if self.is_admin:
            return True
        return self.is_vet and pet.clinic_id == self.clinic_id

    def can_change_photo(self, pet):
        """Vets and admins change any pet's photo; a pet owner changes photos of their own pets."""
        if self.is_admin or self.is_vet:
            return True
        return self.owner_id is not None and self.pets().filter(pk=pet.pk).exists()

    def can_archive(self, record):
        """Admins archive anything but clinics; vets only their own clinic's records; front desk nothing."""
        if isinstance(record, Clinic):
            return False
        if self.is_admin:
            return True
        return self.is_vet and self.record_clinic_id(record) == self.clinic_id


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
    return for_request(request).can_write_resource(resource)


def can_edit(request, record):
    return for_request(request).can_edit(record)


def can_archive(request, record):
    return for_request(request).can_archive(record)


def can_add_visit(request, pet):
    return for_request(request).can_add_visit(pet)


def can_change_photo(request, pet):
    return for_request(request).can_change_photo(pet)


def records(request, model):
    return getattr(for_request(request), RESOURCES[model])()
