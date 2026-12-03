from django.db.models import Prefetch

from .models import HealthCategory, HealthEntry, HealthState, Medication, PetOwnership


def basics(record, access, can_archive=True):
    update = access.is_admin if record._meta.model_name == "clinic" else access.can_write
    return {
        "id": record.pk,
        "updated_at": record.updated_at.isoformat(),
        "permissions": {"update": update, "edit": update, "archive": update and can_archive},
    }


def owner_summary(owner):
    return {
        "id": owner.pk,
        "name": str(owner),
        "first_name": owner.first_name,
        "last_name": owner.last_name,
        "phone": owner.phone,
        "clinic_id": owner.clinic_id,
    }


def owner_data(owner, access, detail=False):
    data = {
        **basics(owner, access),
        **owner_summary(owner),
        "email": owner.email,
    }
    if detail:
        pets = with_owners(access.pets(), access).filter(
            ownerships__owner_id=owner.pk, ownerships__archived_at__isnull=True,
        )
        data.update(
            address=owner.address,
            emergency_contact_name=owner.emergency_contact_name,
            emergency_contact_phone=owner.emergency_contact_phone,
            notes=owner.notes,
            pets=[pet_summary(pet) for pet in pets.order_by("name", "pk")],
        )
    return data


def with_owners(pets, access):
    ownerships = PetOwnership.objects.filter(
        archived_at__isnull=True, owner_id__in=access.owners().values("pk"),
    ).select_related("owner").order_by("-is_primary", "pk")
    return pets.prefetch_related(Prefetch("ownerships", queryset=ownerships, to_attr="visible_ownerships"))


def pet_summary(pet):
    ownership = next(iter(pet.visible_ownerships), None)
    owner = ownership.owner if ownership else None
    return {
        "id": pet.pk,
        "name": pet.name,
        "species": pet.species,
        "species_label": pet.get_species_display(),
        "breed": pet.breed,
        "microchip_id": pet.microchip_id,
        "owner_id": owner.pk if owner else None,
        "owner_name": str(owner) if owner else "",
        "owner_first_name": owner.first_name if owner else "",
        "owner_last_name": owner.last_name if owner else "",
        "owner_phone": owner.phone if owner else "",
        "clinic_id": pet.clinic_id,
    }


def finding(state, text):
    return {"state": state, "text": text if state == HealthState.RECORDED else ""}


def pet_findings(pet):
    entries = {category: [] for category in HealthCategory.values}
    for category, name in HealthEntry.objects.filter(
        pet=pet, archived_at__isnull=True,
    ).order_by("pk").values_list("category", "name"):
        entries[category].append(name)
    return {
        "allergies": finding(pet.allergies_state, "\n".join(entries[HealthCategory.ALLERGY])),
        "chronic_conditions": finding(
            pet.chronic_conditions_state, "\n".join(entries[HealthCategory.CHRONIC_CONDITION]),
        ),
        "procedures": finding(pet.procedures_state, pet.procedures),
    }


def pet_data(pet, access, detail=False):
    data = {**basics(pet, access), **pet_summary(pet)}
    if detail:
        visits = with_visit_details(access.visits().filter(pet=pet)).order_by("-occurred_at", "-pk")
        medications = list(access.medications().filter(pet=pet).order_by("name", "pk"))
        state = HealthState.RECORDED if any(med.status == Medication.Status.ACTIVE for med in medications) else HealthState.UNKNOWN
        data.update(
            adopted=pet.adopted,
            age=pet.age,
            date_of_birth=pet.date_of_birth,
            is_birth_date_estimated=pet.is_birth_date_estimated,
            weight_lbs=pet.weight_lbs,
            sex=pet.sex,
            sex_label=pet.get_sex_display(),
            reproductive_status=pet.reproductive_status,
            reproductive_status_label=pet.get_reproductive_status_display(),
            color_markings=pet.color_markings,
            microchip_status=pet.microchip_status,
            notes=pet.notes,
            critical={**pet_findings(pet), "medications": finding(state, "")},
            ownerships=[
                {"owner_id": ownership.owner_id, "is_primary": ownership.is_primary}
                for ownership in pet.visible_ownerships
            ],
            visits=[visit_data(visit, access) for visit in visits],
            medications=[medication_data(medication, access) for medication in medications],
        )
    return data


def clinic_data(clinic, access, detail=False):
    return {
        **basics(clinic, access, can_archive=False),
        "name": clinic.name,
        "address": clinic.address,
        "phone": clinic.phone,
    }


def with_visit_details(visits):
    return visits.select_related("pet", "clinic", "clinician", "created_by")


def account_name(user):
    return (user.get_full_name() or user.get_username()) if user else ""


def visit_data(visit, access, detail=False):
    data = {
        **basics(visit, access),
        "pet_id": visit.pet_id,
        "pet_name": visit.pet.name,
        "clinic_id": visit.clinic_id,
        "clinic_name": visit.clinic.name,
        "clinician_id": visit.clinician_id,
        "clinician_name": account_name(visit.clinician),
        "entry_type": visit.entry_type,
        "entry_type_label": visit.get_entry_type_display(),
        "occurred_at": visit.occurred_at,
        "status": visit.status,
        "status_label": visit.get_status_display(),
        "reason": visit.reason,
        "presenting_concern": visit.presenting_concern,
    }
    if detail:
        data.update(
            author=account_name(visit.created_by),
            brought_in_by_id=visit.brought_in_by_id if visit.brought_in_by_id and access.owners().filter(
                pk=visit.brought_in_by_id,
            ).exists() else None,
            result=visit.result,
            pre_visit_notes=visit.pre_visit_notes,
            examination_findings=visit.examination_findings,
            diagnostic_results=visit.diagnostic_results,
            assessment=visit.assessment,
            treatment=visit.treatment,
            follow_up=visit.follow_up,
            notes=visit.notes,
            medications=[
                medication_data(medication, access)
                for medication in access.medications().filter(visit=visit).order_by("pk")
            ],
        )
    return data


def medication_data(medication, access, detail=False):
    return {
        **basics(medication, access),
        "pet_id": medication.pet_id,
        "visit_id": medication.visit_id,
        "name": medication.name,
        "directions": medication.directions,
        "status": medication.status,
        "status_label": medication.get_status_display(),
        "active": medication.status == Medication.Status.ACTIVE,
        "started_on": medication.started_on,
        "ended_on": medication.ended_on,
        "active_ingredient": medication.active_ingredient,
        "fda_application_number": medication.fda_application_number,
        "catalog_source": medication.catalog_source,
        "catalog_reference": medication.catalog_reference,
        "clinical_attention": medication.clinical_attention,
        "clinical_attention_label": medication.get_clinical_attention_display(),
    }
