# VERT Test Report

## Metamorphic testing

**Result:** 11 of 11 relations passed.

### MR1 — Case-insensitive pet search

**Relation:** Changing the capitalization of a pet search query must not change the matching options.

**Test case 1 (source):** Type `pepper` in the Visit Pet combobox with Pepper and Fern as authorized choices.

**Test case 2 (follow-up):** Type `pEpPeR` with the same options.

**Result: Pass.** The exact option list was equal and contained one Pepper match.

**Relevant unit(s)**

[frontend/src/components/PetCombobox.jsx](../frontend/src/components/PetCombobox.jsx)

```jsx
export default function PetCombobox({ inputAttributes, pets, value, onSelect }) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState(null);
  const [activeIndex, setActiveIndex] = useState(-1);
  const activeOption = useRef(null);
  const listId = `${inputAttributes.id}-options`;
  const selected = pets.find((pet) => String(pet.id) === String(value));
  const term = query?.trim().toLowerCase() ?? '';
  const matches = pets.filter((pet) => lookupText(pet).includes(term));
  const active = open ? matches[activeIndex] : undefined;
```

[frontend/src/utils/labels.js](../frontend/src/utils/labels.js)

```javascript
export function lookupText(record, owner = petOwner(record)) {
  return [
    record.id,
    record.name,
    record.first_name,
    record.last_name,
    record.pet_name,
    record.owner_name,
    record.owner_id,
    record.email,
    record.phone,
    record.microchip_id,
    record.address,
    ownerLabel(owner),
    ...(record.pets || []).map((pet) => petLabel(pet, record)),
  ]
    .join(' ')
    .toLowerCase();
```

**Test script**

[frontend/src/test/RecordForm.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/RecordForm.test.jsx)

```jsx
  const visitAssignment = {
    clinic_id: 2,
    clinic_name: 'Test clinic',
    clinician_id: 5,
    clinician_name: 'Test clinician',
  };
  const visitPets = [
    { id: 11, name: 'Pepper', owner_id: 101, owner_last_name: 'Smith', microchip_id: 'FICT0001' },
    { id: 12, name: 'Fern', owner_id: 102, owner_last_name: 'Rivera', microchip_id: 'FICT0002' },
  ];
  const visitOptions = {
    pets: visitPets,
    visit_assignment: visitAssignment,
    clinicians: [
      { id: 5, name: 'Test clinician', clinic_id: 2 },
      { id: 6, name: 'Second vet', clinic_id: 2 },
      { id: 7, name: 'Other clinic vet', clinic_id: 3 },
    ],
    visit_statuses: [{ value: 'completed', label: 'Completed' }],
  };

  it.each([
    ['MR1', 'pEpPeR'],
    ['MR2', '  pepper  '],
  ])('%s preserves pet matches for an equivalent query', async (_id, followUp) => {
    const user = userEvent.setup();
    setup({ options: async () => visitOptions }, { kind: 'visit' });
    const pet = await screen.findByRole('combobox', { name: 'Pet' });
    const matches = async (query) => {
      await user.clear(pet);
      await user.type(pet, query);
      const list = await screen.findByRole('listbox', { name: 'Pets' });
      return within(list).getAllByRole('option').map((option) => option.textContent);
    };
    const source = await matches('pepper');
    expect(source).toHaveLength(1);
    expect(source[0]).toContain('Pepper');
    expect(await matches(followUp)).toEqual(source);
  });
```

### MR2 — Whitespace-tolerant pet search

**Relation:** Adding leading or trailing whitespace to a pet search query must not change the matching options.

**Test case 1 (source):** Type `pepper` in the Visit Pet combobox with Pepper and Fern as authorized choices.

**Test case 2 (follow-up):** Type `  pepper  ` with the same options.

**Result: Pass.** The exact option list was equal and contained one Pepper match.

**Relevant unit(s):** `PetCombobox.jsx` and `labels.js` (source shown in MR1).

**Test script:** `RecordForm.test.jsx` — MR2 parameter in the script shown in MR1.

### MR3 — Cross-clinic lookup and clinic dashboard

**Relation:** Adding a visit at another clinic must expand cross-clinic lookup without changing the original clinic dashboard.

**Test case 1 (source):** Clinic A's veterinarian schedules a local visit. The Visits lookup returns that visit and the veterinarian and front-desk dashboard counts are 1.

**Test case 2 (follow-up):** Clinic B's veterinarian schedules a second visit. Clinic A's two users read lookup and dashboard again.

**Result: Pass.** Lookup returned both visit IDs for each Clinic A user, while their dashboard rows and counts stayed the same. Clinic B's veterinarian also saw both lookup IDs and a count of 1.

**Relevant unit(s)**

[apps/vert_core/access.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/access.py)

```python
    def pets(self):
        pets = Pet.objects.filter(archived_at__isnull=True)
        if self.sees_everything:
            return pets
        if self.owner_id is not None:
            return pets.filter(ownerships__owner_id=self.owner_id, ownerships__archived_at__isnull=True)
        return pets.none()

    def visits(self):
        return Visit.objects.filter(archived_at__isnull=True, pet__in=self.pets())
```

[apps/vert_core/frontend_api.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_api.py)

```python
@endpoint("visits", "GET", "POST")
def visits(request):
    if request.method == "POST":
        assignment = access.for_request(request)
        if assignment.is_admin and not assignment.home_clinics().exists():
            return message(403, "An active clinic is required to create a visit.")
        return save(request, write_visit, VISIT_NAMES, visit_response)
    rows = shapes.visit_rows(access.records(request, Visit)).order_by("-occurred_at", "-pk")
    return JsonResponse([{**shapes.visit_item(row), **shapes.audit_fields(request, row, "visits")} for row in rows], safe=False)
```

[apps/vert_core/frontend_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_records.py)

```python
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
```

**Test script**

[apps/vert_core/tests_metamorphic.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/tests_metamorphic.py)

```python
    def test_mr3_clinic_b_visit_leaves_clinic_a_dashboard_unchanged_but_is_found_in_lookup(self):
        self.client.force_login(self.provider_a)
        local = self.create_visit(self.pet_a)
        source_list = self.get_data("visits/")
        source_dashboard = self.get_data("dashboard/")
        self.assertEqual([row["id"] for row in source_list], [local["id"]])
        self.assertEqual(source_dashboard["upcoming_visit_count"], 1)
        self.client.force_login(self.teammate)
        staff_source = self.get_data("dashboard/")
        self.assertEqual([row["id"] for row in staff_source["upcoming_visits"]], [local["id"]])
        self.assertEqual(staff_source["upcoming_visit_count"], 1)

        self.client.force_login(self.provider_b)
        other = self.create_visit(self.pet_b)
        self.assertEqual({row["id"] for row in self.get_data("visits/")}, {local["id"], other["id"]})
        self.assertEqual(self.get_data("dashboard/")["upcoming_visit_count"], 1)
        self.client.force_login(self.provider_a)
        followup_list = self.get_data("visits/")
        followup_dashboard = self.get_data("dashboard/")
        # The Visits lookup covers every clinic; the dashboard stays on clinic A.
        self.assertEqual({row["id"] for row in followup_list}, {local["id"], other["id"]})
        self.assertEqual(followup_dashboard["upcoming_visits"], source_dashboard["upcoming_visits"])
        self.assertEqual(followup_dashboard["upcoming_visit_count"], source_dashboard["upcoming_visit_count"])

        self.client.force_login(self.teammate)
        self.assertEqual({row["id"] for row in self.get_data("visits/")}, {local["id"], other["id"]})
        staff_followup = self.get_data("dashboard/")
        self.assertEqual(staff_followup["upcoming_visits"], staff_source["upcoming_visits"])
        self.assertEqual(staff_followup["upcoming_visit_count"], staff_source["upcoming_visit_count"])
```

### MR4 — Personal activity attribution

**Relation:** Activity authored by a different veterinarian must not change the original veterinarian’s personal recent records.

**Test case 1 (source):** A veterinarian completes a visit and receives their own recent activity record. A same-clinic veterinarian starts with no history.

**Test case 2 (follow-up):** The second veterinarian authors a visit for Clover and assigns the first veterinarian as clinician.

**Result: Pass.** The second veterinarian received the Clover activity. The first veterinarian's exact list stayed unchanged. This is an API response field. The current dashboard page omits the personal list.

**Relevant unit(s)**

[apps/vert_core/frontend_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_records.py)

```python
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
```

**Test script**

[apps/vert_core/tests_metamorphic.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/tests_metamorphic.py)

```python
    def test_mr4_teammate_activity_leaves_personal_recents_unchanged(self):
        self.client.force_login(self.provider_a)
        own = self.create_visit(self.pet_a, status="completed", occurred_at=self.now.isoformat())
        source = self.get_data("dashboard/")["recent_records"]
        self.assertEqual([(row["id"], row["record_id"]) for row in source], [(self.pet_a.pk, own["id"])])

        colleague = account("fixture-a-colleague", Profile.Role.VETERINARIAN, clinic=self.clinic_a)
        self.client.force_login(colleague)
        self.assertEqual(self.get_data("dashboard/")["recent_records"], [])
        teammate_visit = self.create_visit(
            self.pet_a2, status="completed", occurred_at=self.now.isoformat(), clinician_id=self.provider_a.pk,
        )
        teammate_recent = self.get_data("dashboard/")["recent_records"]
        self.assertEqual([row["record_id"] for row in teammate_recent], [teammate_visit["id"]])
        self.client.force_login(self.provider_a)
        followup = self.get_data("dashboard/")["recent_records"]
        self.assertEqual(followup, source)
```

### MR5 — Sex-dependent reproductive status

**Relation:** Changing sex must replace sex-specific reproductive status options, clear incompatible selections, and preserve shared choices.

**Test case 1 (source):** Select Male and Neutered.

**Test case 2 (follow-up):** Switch to Female, choose Intact, and then switch to Unknown.

**Result: Pass.** Female replaced Neutered with Spayed and cleared the incompatible selection. Both sexes shared Intact and Unknown, and Intact stayed selected for Unknown.

**Relevant unit(s)**

[frontend/src/utils/validation.js](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/utils/validation.js)

```javascript
export function validReproductiveStatus(sex, status) {
  return !status || status === 'intact' || status === 'unknown' ||
    (sex === 'male' && status === 'neutered') ||
    (sex === 'female' && status === 'spayed');
}
```

[frontend/src/forms/RecordForm.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/forms/RecordForm.jsx)

```jsx
  function fieldOptions(field) {
    let choices = field.options || options.data?.[field.source] || [];
    if (field.source === 'clinicians') {
      choices = choices.filter((item) => String(item.clinic_id) === String(visitClinicId));
    }
    if (field.source === 'visits' && values.pet_id) {
      choices = choices.filter((item) => !item.pet_id || String(item.pet_id) === String(values.pet_id));
    }
    if (field.name === 'reproductive_status') {
      choices = choices.filter((item) => validReproductiveStatus(values.sex, item.value));
    }
    return choices.map((item) => {
      if (field.source === 'owners') return { ...item, label: ownerLabel(item) };
      if (field.source === 'pets') return { ...item, label: petLabel(item) };
      return item;
    });
  }
  function update(name, value, selection = null) {
    if (kind === 'medication' && name === 'name') setCatalogId(selection);
    setValues((current) => {
      const next = { ...current, [name]: value };
      if (kind === 'medication' && name === 'pet_id' && value !== current.pet_id) next.visit_id = '';
      if (kind === 'visit' && name === 'clinic_id' && value !== current.clinic_id) {
        // The vet must work at the chosen clinic: keep the user if they do, otherwise choose again.
        const self = visitAssignment?.clinician_id;
        next.clinician_id = vetAtClinic(self, value) ? String(self) : '';
      }
      if (kind === 'pet' && name === 'sex' && !validReproductiveStatus(value, current.reproductive_status)) {
        next.reproductive_status = '';
      }
      if (kind === 'pet' && name === 'microchip_id' && value.trim()) next.microchip_status = 'yes';
      for (const field of definition.fields) {
        if (field.type === 'checkbox' && field.when && !field.when(next))
          next[field.name] = false;
      }
      return next;
    });
    setErrors((current) => ({
```

**Test script**

[frontend/src/test/RecordForm.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/RecordForm.test.jsx)

```jsx
  it('MR5 swaps sex-specific status choices and keeps shared choices', async () => {
    const user = userEvent.setup();
    const choices = (values) => values.map((label) => ({ value: label.toLowerCase(), label }));
    setup({ options: async () => ({
      sex: choices(['Male', 'Female', 'Unknown']),
      reproductive_statuses: choices(['Intact', 'Neutered', 'Spayed', 'Unknown']),
    }) }, { kind: 'pet' });
    const sex = await screen.findByRole('combobox', { name: 'Sex' });
    const reproductive = screen.getByRole('combobox', { name: 'Reproductive status' });
    const available = () => within(reproductive).getAllByRole('option')
      .filter((option) => option.value).map((option) => option.textContent);

    expect(available()).toEqual(['Intact', 'Unknown']);
    await user.selectOptions(sex, 'male');
    const male = available();
    expect(male).toEqual(['Intact', 'Neutered', 'Unknown']);
    await user.selectOptions(reproductive, 'neutered');
    await user.selectOptions(sex, 'female');
    const female = available();
    expect(female.filter((choice) => !male.includes(choice))).toEqual(['Spayed']);
    expect(male.filter((choice) => !female.includes(choice))).toEqual(['Neutered']);
    expect(female.filter((choice) => male.includes(choice))).toEqual(['Intact', 'Unknown']);
    expect(reproductive).toHaveValue('');
    await user.selectOptions(reproductive, 'intact');
    await user.selectOptions(sex, 'unknown');
    expect(available()).toEqual(['Intact', 'Unknown']);
    expect(reproductive).toHaveValue('intact');
  });
```

### MR6 — Visit clinic and clinician assignment

**Relation:** Changing clinic or clinician identifiers must reject ineligible assignments and accept eligible same-clinic clinicians.

**Test case 1 (source):** A veterinarian submits a valid visit without clinic or clinician IDs.

**Test case 2 (follow-up):** Send the other clinic ID, a front-desk user's clinician ID, and then an eligible same-clinic veterinarian ID in separate requests.

**Result: Pass.** The original returned 201 with the provider and clinic assigned. The first two variants returned 400 with the corresponding field error and created no rows. The eligible variant returned 201 and stored the chosen clinician with the original provider as creator.

**Relevant unit(s)**

[apps/vert_core/frontend_api.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_api.py)

```python
def fixed_association(body, field, identifier):
    if field not in body or (body[field] is None and identifier is None):
        return
    if shapes.as_id(body[field]) != identifier or identifier is None:
        raise shapes.error(field, "This record's association cannot be changed.")
```

[apps/vert_core/frontend_api.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_api.py)

```python
def visit_clinician(request, body, clinic):
    """The vet for a new visit: an active, approved veterinarian at the visit's clinic.
    A vet who leaves it out is the vet; anyone else (clinic staff, admins) must choose one."""
    vets = shapes.clinicians(request).filter(profile__clinic=clinic)
    if body.get("clinician_id") is None:
        if vets.filter(pk=request.user.pk).exists():
            return request.user
        raise shapes.error("clinician_id", "Choose the veterinarian for this visit.")
    return shapes.related(body, "clinician_id", vets)
```

[apps/vert_core/frontend_api.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_api.py)

```python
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
```

**Test script**

[apps/vert_core/tests_metamorphic.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/tests_metamorphic.py)

```python
    def test_mr6_request_identity_allows_only_eligible_clinic_and_clinician(self):
        self.client.force_login(self.provider_a)
        payload = self.visit_payload(self.pet_a)
        source = self.write("post", "visits/", payload)
        self.assertEqual(source.status_code, 201, source.content)
        visit_id = source.json()["id"]
        self.assertEqual(source.json()["clinic_id"], self.clinic_a.pk)
        self.assertEqual(source.json()["clinician_id"], self.provider_a.pk)

        for field, other_id in (("clinic_id", self.clinic_b.pk), ("clinician_id", self.teammate.pk)):
            with self.subTest(field=field):
                followup = self.write("post", "visits/", {**payload, field: other_id})
                self.assertEqual(followup.status_code, 400, followup.content)
                self.assertEqual(set(followup.json()["errors"]), {field})
        self.assertEqual(list(Visit.objects.values_list("id", "clinic_id", "clinician_id", "created_by_id")), [
            (visit_id, self.clinic_a.pk, self.provider_a.pk, self.provider_a.pk),
        ])

        colleague = account("fixture-a-clinician", Profile.Role.VETERINARIAN, clinic=self.clinic_a)
        followup = self.write("post", "visits/", {**payload, "clinician_id": colleague.pk})
        self.assertEqual(followup.status_code, 201, followup.content)
        assigned = Visit.objects.get(pk=followup.json()["id"])
        self.assertEqual(assigned.clinic_id, self.clinic_a.pk)
        self.assertEqual(assigned.clinician_id, colleague.pk)
        self.assertEqual(assigned.created_by_id, self.provider_a.pk)
```

### MR7 — Upcoming visit count and rows

**Relation:** Adding one eligible upcoming visit must increase the upcoming visit count by one and add its ID to the list.

**Test case 1 (source):** Clinic A's veterinarian has one eligible future visit.

**Test case 2 (follow-up):** The same veterinarian adds an eligible future visit for another patient.

**Result: Pass.** The count rose from 1 to 2 and the resulting IDs were exactly the original and new visit IDs.

**Relevant unit(s)**

[apps/vert_core/frontend_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_records.py)

```python
    upcoming = upcoming.filter(status__in=OPEN_STATUSES, occurred_at__gte=now)
    # An admin can narrow the upcoming visits to one clinic (the Upcoming Visit Clinic picker).
    if clinic_id is not None:
        upcoming = upcoming.filter(clinic_id=clinic_id)
    upcoming_visits = [visit_item(visit) for visit in visit_rows(upcoming).order_by("occurred_at", "pk")]
```

[apps/vert_core/frontend_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_records.py)

```python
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
```

**Test script**

[apps/vert_core/tests_metamorphic.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/tests_metamorphic.py)

```python
    def test_mr7_eligible_local_visit_adds_one_to_upcoming_count(self):
        self.client.force_login(self.provider_a)
        existing = self.create_visit(self.pet_a2)
        source = self.get_data("dashboard/")
        source_ids = [row["id"] for row in source["upcoming_visits"]]
        self.assertEqual(source_ids, [existing["id"]])
        self.assertEqual(source["upcoming_visit_count"], 1)

        added = self.create_visit(self.pet_a)
        followup = self.get_data("dashboard/")
        followup_ids = [row["id"] for row in followup["upcoming_visits"]]
        self.assertCountEqual(followup_ids, [*source_ids, added["id"]])
        self.assertEqual(followup["upcoming_visit_count"], source["upcoming_visit_count"] + 1)
```

### MR8 — Clinical information persistence

**Relation:** Retrieving a saved visit through another authorized user must preserve the submitted clinical information and record relationships.

**Test case 1 (source):** A veterinarian creates a completed visit with clinical fields, an associated owner and a multiline note.

**Test case 2 (follow-up):** A teammate retrieves that visit by ID.

**Result: Pass.** Both responses preserved the supplied fields and the encounter instant, patient, clinic, clinician and author.

**Relevant unit(s)**

[apps/vert_core/services.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/services.py)

```python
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
```

[apps/vert_core/frontend_api.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_api.py)

```python
def visit(request, pk):
    row = find(shapes.visit_rows(access.records(request, Visit)), pk)
    if row is None:
        return not_found()
    if request.method == "PATCH":
        return save(request, write_visit, VISIT_NAMES, visit_response, row)
    if request.method == "DELETE":
        return archive(request, row)
    return JsonResponse(shapes.visit_detail(request, row))
```

[apps/vert_core/frontend_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_records.py)

```python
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
```

[apps/vert_core/frontend_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_records.py)

```python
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
```

**Test script**

[apps/vert_core/tests_metamorphic.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/tests_metamorphic.py)

```python
    def test_mr8_retrieved_visit_preserves_saved_clinical_information(self):
        self.client.force_login(self.provider_a)
        clinical = {
            "entry_type": "checkup", "status": "completed", "presenting_concern": "Fictional routine review",
            "reason": "Fictional review", "result": "Fictional result", "pre_visit_notes": "Reported resting",
            "examination_findings": "Alert", "diagnostic_results": "Sample reviewed", "assessment": "Stable",
            "treatment": "Observation", "follow_up": "Contact clinic", "notes": "Fictional note\nSecond line",
            "brought_in_by_id": self.owner_a.pk,
        }
        source = self.create_visit(self.pet_a, occurred_at=self.now.isoformat(), **clinical)
        self.client.force_login(self.teammate)
        followup = self.get_data(f"visits/{source['id']}/")
        for record in (source, followup):
            self.assertEqual({name: record[name] for name in clinical}, clinical)
            self.assertEqual(parse_datetime(record["occurred_at"]), self.now)
            self.assertEqual(record["pet_id"], self.pet_a.pk)
            self.assertEqual(record["clinic_id"], self.clinic_a.pk)
            self.assertEqual(record["clinician_id"], self.provider_a.pk)
            self.assertEqual(record["author"], self.provider_a.username)
```

### MR9 — Equivalent telephone display

**Relation:** Equivalent telephone representations, including a previously formatted output, must produce the same display value.

**Test case 1 (source):** Format `2695550100`.

**Test case 2 (follow-up):** Format dotted, padded, hyphenated and already formatted variants.

**Result: Pass.** Every input returned `(269) 555-0100`, including the prior output.

**Relevant unit(s)**

[frontend/src/utils/phone.js](../frontend/src/utils/phone.js)

```javascript
export function formatPhone(raw) {
  const text = String(raw ?? '');
  const start = text.trimStart();
  // Leave foreign numbers and invalid input available for server validation.
  if (start.startsWith('+') && !start.startsWith('+1')) return text;
  if (!/^\+?[0-9\s().-]*$/.test(start)) return text;

  const digits = start.replace(/\D/g, '');
  const prefix = start.startsWith('+1') ? '+1' : digits.startsWith('1') ? '1' : '';
  const national = prefix ? digits.slice(1) : digits;
  if (national.length > 10) return text;
  if (!national) return prefix;

  let formatted;
  if (national.length <= 3) formatted = `(${national}`;
  else if (national.length <= 6) formatted = `(${national.slice(0, 3)}) ${national.slice(3)}`;
  else formatted = `(${national.slice(0, 3)}) ${national.slice(3, 6)}-${national.slice(6)}`;
  return prefix ? `${prefix} ${formatted}` : formatted;
}
```

**Test script**

[frontend/src/test/Phone.test.jsx](../frontend/src/test/Phone.test.jsx)

```jsx
  it('MR9 formats equivalent national inputs identically and idempotently', () => {
    const source = formatPhone('2695550100');
    expect(source).toBe('(269) 555-0100');
    for (const variant of ['269.555.0100', '  (269) 555-0100  ', '269-555 0100', source]) {
      expect(formatPhone(variant)).toBe(source);
    }
  });
```

### MR10 — Telephone separator boundaries

**Relation:** Typing one additional digit and then deleting it must restore the original displayed value across formatting boundaries.

**Test case 1 (source):** Type `269` and `269555` in separate trials.

**Test case 2 (follow-up):** Type one more digit and press Backspace in each trial.

**Result: Pass.** The displays changed to `(269) 5` and `(269) 555-5`, then returned to `(269` and `(269) 555` respectively.

**Relevant unit(s)**

[frontend/src/components/ui.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/components/ui.jsx)

```jsx
function formatPhoneInput(input) {
  const raw = input.value;
  const formatted = formatPhone(raw);
  if (formatted === raw) return formatted;

  // Keep the cursor next to the same digit when punctuation is added or removed.
  const digitsBeforeCaret = raw.slice(0, input.selectionStart).replace(/\D/g, '').length;
  const previousDigit = [...formatted.matchAll(/\d/g)][digitsBeforeCaret - 1];
  const caret = previousDigit ? previousDigit.index + 1 : 0;
  input.value = formatted;
  input.setSelectionRange(caret, caret);
  return formatted;
}

export function Field({ field, value, error, onChange, options = [], recordedAttention }) {
  const { name, label, type = 'text', required, hint } = field;
  // Share the field ID and error info with the search pickers.
  const inputAttributes = {
    id: name,
    name,
    required,
    'aria-invalid': Boolean(error),
    'aria-describedby': `${name}-help${error ? ` ${name}-error` : ''}`,
  };
  const props = {
    ...inputAttributes,
    ...(type === 'checkbox'
      ? { checked: value === true }
      : { value: type === 'tel' ? formatPhone(value) : (value ?? '') }),
    onChange: (event) => {
      const input = event.currentTarget;
      if (type === 'tel') onChange(name, formatPhoneInput(input));
      else onChange(name, type === 'checkbox' ? input.checked : input.value);
    },
  };
```

**Test script**

[frontend/src/test/Phone.test.jsx](../frontend/src/test/Phone.test.jsx)

```jsx
  it('MR10 typing then backspacing one digit restores the value across separator boundaries', async () => {
    const user = userEvent.setup();
    render(<PhoneInput />);
    const phone = screen.getByRole('textbox', { name: 'Phone' });

    for (const [digits, before, after] of [
      ['269', '(269', '(269) 5'],
      ['269555', '(269) 555', '(269) 555-5'],
    ]) {
      await user.clear(phone);
      await user.type(phone, digits);
      expect(phone).toHaveValue(before);
      await user.keyboard('5');
      expect(phone).toHaveValue(after);
      await user.keyboard('{Backspace}');
      expect(phone).toHaveValue(before);
    }
  });
```

### MR11 — Canonical owner phone numbers

**Relation:** Changing only the formatting of owner telephone numbers must preserve their canonical stored values.

**Test case 1 (source):** POST owner contact and emergency contact numbers in compact US and UK formats.

**Test case 2 (follow-up):** PATCH the same numbers with spaces and punctuation, then GET the owner and read the persisted row.

**Result: Pass.** Responses and stored values agreed on `+12695550100` and `+442079460958`.

**Relevant unit(s)**

[apps/vert_core/frontend_api.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_api.py)

```python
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
```

[apps/vert_core/frontend_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_records.py)

```python
def phone(value, key):
    try:
        return normalize_phone(value)
    except ValidationError as problem:
        raise ValidationError({key: problem.messages}) from None
```

[apps/vert_core/normalize.py](../apps/vert_core/normalize.py)

```python
def normalize_phone(raw):
    """Return the number in E.164 form (+12695550100), or "" for an empty input."""
    if raw is None:
        return ""
    if not isinstance(raw, str):
        raise ValidationError(PHONE_HELP)
    text = re.sub(r"[\s\-.()]", "", raw)
    if text == "":
        return ""
    if text.startswith("+1"):  # +1 numbers: exactly 10 digits, and the area code never starts with 0 or 1
        if re.fullmatch(r"\+1[2-9][0-9]{9}", text):
            return text
    elif re.fullmatch(r"\+[1-9][0-9]{7,14}", text):
        return text
    elif re.fullmatch(r"[2-9][0-9]{9}", text):
        return "+1" + text
    elif re.fullmatch(r"1[2-9][0-9]{9}", text):
        return "+" + text
    raise ValidationError(PHONE_HELP)
```

**Test script**

[apps/vert_core/tests_phone.py](../apps/vert_core/tests_phone.py)

```python
    def test_mr11_equivalent_formats_keep_canonical_owner_phones(self):
        self.client.force_login(self.provider)
        source = self.write("post", "owners/", {
            "first_name": "Fictional", "last_name": "Caller",
            "phone": "2695550100", "emergency_contact_phone": "+442079460958",
        })
        self.assertEqual(source.status_code, 201, source.content)
        path = f"owners/{source.json()['id']}/"
        follow_up = self.write("patch", path, {
            "phone": "+1 (269) 555-0100", "emergency_contact_phone": "+44 (20) 7946-0958",
        })
        self.assertEqual(follow_up.status_code, 200, follow_up.content)
        detail = self.client.get(API + path)
        self.assertEqual(detail.status_code, 200, detail.content)
        owner = Owner.objects.get(pk=source.json()["id"])
        for field, expected in {"phone": "+12695550100", "emergency_contact_phone": "+442079460958"}.items():
            for response in (source, follow_up, detail):
                self.assertEqual(response.json()[field], expected)
            self.assertEqual(getattr(owner, field), expected)
```

**Shared test setup:** The full scripts and their fixtures are in the submitted source files linked above, including `apps/vert_core/tests_final_records.py` (`FinalRecordFixture`).

## Mutation testing

Baseline: 73 Django and 142 Vitest tests passed. Both complete Django and Vitest suites ran against each of the 16 final mutants (215 tests per mutant). Playwright was not run in this mutation experiment. The final runs used isolated SQLite and mocked frontend API responses, not PostgreSQL or live openFDA. Both suites passed after source restoration.

**Final results:** 16 killed, 0 survived, 0 invalid, 0 timed out. Mutation score: 100% (16/16). M10 was rerun after an incomplete initial run; M11–M16 were completed in a separate run. The final results below reflect completed runs.

**Mutation script:** [scripts/mutation_test.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/scripts/mutation_test.py)

| Operator | Definition | Generated | Killed |
| --- | --- | --- | --- |
| Statement deletion | Remove a statement, such as the dashboard queryset assignment or caret update. | M01, M14 | 2 of 2 |
| Return value replacement | Return a different value from an existing branch. | M02, M13 | 2 of 2 |
| Boolean constant replacement | Replace a computed Boolean decision with a fixed value. | M03 | 1 of 1 |
| Predicate replacement | Change a test for membership, scope, a prefix, or a digit pattern. | M04, M06, M12, M15 | 4 of 4 |
| Arithmetic expression replacement | Alter a numeric calculation by adding one to the count. | M05 | 1 of 1 |
| Method call deletion | Remove a normalization call from a chained expression. | M07, M08 | 2 of 2 |
| Logical operator replacement | Replace an AND with an OR. | M09 | 1 of 1 |
| Relational operator replacement | Replace a comparison symbol at a value or boundary check. | M10, M16 | 2 of 2 |
| Conditional negation | Reverse the condition that decides whether a check runs. | M11 | 1 of 1 |

| Mutant | Unit and effect | Django executed | Vitest executed | Outcome | Killing tests |
| --- | --- | --- | --- | --- | --- |
| [M01](#m01) | [`dashboard`](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_records.py). Remove clinic scoping from the dashboard’s visit queryset. | `73` | `142` | Killed | [T01](#t01), [T02](#t02), [T03](#t03) |
| [M02](#m02) | [`visit_clinician`](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_api.py). Ignore a supplied clinician and fall back to the requesting user. | `73` | `142` | Killed | [T04](#t04), [T05](#t05), [T06](#t06) |
| [M03](#m03) | [`endpoint.checked`](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_api.py). Treat any resource write as allowed at the endpoint wrapper. | `73` | `142` | Killed | [T04](#t04), [T07](#t07), [T08](#t08), [T09](#t09) |
| [M04](#m04) | [`personal_recent_records`](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_records.py). Attribute an update to the requester whenever a last editor exists. | `73` | `142` | Killed | [T10](#t10), [T11](#t11) |
| [M05](#m05) | [`dashboard`](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_records.py). Inflate the upcoming visit count by one. | `73` | `142` | Killed | [T12](#t12), [T09](#t09), [T03](#t03), [T13](#t13) |
| [M06](#m06) | [`Pet.clean`](../apps/vert_core/models.py). Accept any known reproductive status regardless of sex. | `73` | `142` | Killed | [T14](#t14) |
| [M07](#m07) | [`PetCombobox`](../frontend/src/components/PetCombobox.jsx). Keep leading and trailing whitespace in the pet search query. | `73` | `142` | Killed | [T15](#t15) |
| [M08](#m08) | [`PetCombobox`](../frontend/src/components/PetCombobox.jsx). Keep the original case of the pet search query. | `73` | `142` | Killed | [T16](#t16), [T17](#t17) |
| [M09](#m09) | [`validReproductiveStatus`](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/utils/validation.js). Accept a Female pet or Spayed status independently of the other value. | `73` | `142` | Killed | [T18](#t18) |
| [M10](#m10) | [`validate`](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/utils/validation.js). Invert the empty-string check for required fields. | `73` | `142` | Killed | [T19](#t19), [T20](#t20), [T21](#t21), [T22](#t22), [T23](#t23), [T24](#t24), [T25](#t25), [T26](#t26), [T27](#t27), [T17](#t17), [T28](#t28), [T29](#t29), [T30](#t30), [T31](#t31), [T32](#t32), [T33](#t33), [T34](#t34) |
| [M11](#m11) | [`write_visit`](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_api.py). Run the clinic association check only when the clinic field has no value. | `73` | `142` | Killed | [T06](#t06) |
| [M12](#m12) | [`formatPhone`](../frontend/src/utils/phone.js). Let a non-+1 international value enter the national formatter. | `73` | `142` | Killed | [T35](#t35) |
| [M13](#m13) | [`formatPhone`](../frontend/src/utils/phone.js). Truncate an oversized national number to ten digits. | `73` | `142` | Killed | [T36](#t36) |
| [M14](#m14) | [`formatPhoneInput`](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/components/ui.jsx). Omit repositioning the caret after telephone formatting. | `73` | `142` | Killed | [T37](#t37) |
| [M15](#m15) | [`normalize_phone`](../apps/vert_core/normalize.py). Accept 0 or 1 as the first area-code digit after +1. | `73` | `142` | Killed | [T38](#t38) |
| [M16](#m16) | [`formatPhone`](../frontend/src/utils/phone.js). Treat exactly three national digits like the next formatting group. | `73` | `142` | Killed | [T39](#t39), [T37](#t37) |

### Generated mutants

`-` indicates the original statement; `+` indicates its replacement. A deletion has no replacement.

#### M01

[apps/vert_core/frontend_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_records.py) · `dashboard`

```diff
-        visits = visits.filter(clinic_id=assignment.clinic_id)
```

#### M02

[apps/vert_core/frontend_api.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_api.py) · `visit_clinician`

```diff
-    return shapes.related(body, "clinician_id", vets)
+    return request.user
```

#### M03

[apps/vert_core/frontend_api.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_api.py) · `endpoint.checked`

```diff
-                allowed = access.can_write(request, resource)
+                allowed = True
```

#### M04

[apps/vert_core/frontend_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_records.py) · `personal_recent_records`

```diff
-    activity_at = Case(When(updated_by=request.user, then="updated_at"), When(created_by=request.user, then="created_at"))
+    activity_at = Case(When(updated_by__isnull=False, then="updated_at"), When(created_by=request.user, then="created_at"))
```

#### M05

[apps/vert_core/frontend_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_records.py) · `dashboard`

```diff
-        "upcoming_visit_count": len(upcoming_visits),
+        "upcoming_visit_count": len(upcoming_visits) + 1,
```

#### M06

[apps/vert_core/models.py](../apps/vert_core/models.py) · `Pet.clean`

```diff
-        if self.reproductive_status in self.Reproductive.for_sex(self.sex):
+        if self.reproductive_status in self.Reproductive.values:
```

#### M07

[frontend/src/components/PetCombobox.jsx](../frontend/src/components/PetCombobox.jsx) · `PetCombobox`

```diff
-  const term = query?.trim().toLowerCase() ?? '';
+  const term = query?.toLowerCase() ?? '';
```

#### M08

[frontend/src/components/PetCombobox.jsx](../frontend/src/components/PetCombobox.jsx) · `PetCombobox`

```diff
-  const term = query?.trim().toLowerCase() ?? '';
+  const term = query?.trim() ?? '';
```

#### M09

[frontend/src/utils/validation.js](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/utils/validation.js) · `validReproductiveStatus`

```diff
-    (sex === 'female' && status === 'spayed');
+    (sex === 'female' || status === 'spayed');
```

#### M10

[frontend/src/utils/validation.js](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/utils/validation.js) · `validate`

```diff
-      (text === '' || text === null || text === undefined)
+      (text !== '' || text === null || text === undefined)
```

#### M11

[apps/vert_core/frontend_api.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_api.py) · `write_visit`

```diff
-            if body.get("clinic_id") is not None:
+            if body.get("clinic_id") is None:
```

#### M12

[frontend/src/utils/phone.js](../frontend/src/utils/phone.js) · `formatPhone`

```diff
-  if (start.startsWith('+') && !start.startsWith('+1')) return text;
+  if (start.startsWith('+') && !start.startsWith('+')) return text;
```

#### M13

[frontend/src/utils/phone.js](../frontend/src/utils/phone.js) · `formatPhone`

```diff
-  if (national.length > 10) return text;
+  if (national.length > 10) return national.slice(0, 10);
```

#### M14

[frontend/src/components/ui.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/components/ui.jsx) · `formatPhoneInput`

```diff
-  input.setSelectionRange(caret, caret);
```

#### M15

[apps/vert_core/normalize.py](../apps/vert_core/normalize.py) · `normalize_phone`

```diff
-        if re.fullmatch(r"\+1[2-9][0-9]{9}", text):
+        if re.fullmatch(r"\+1[0-9][0-9]{9}", text):
```

#### M16

[frontend/src/utils/phone.js](../frontend/src/utils/phone.js) · `formatPhone`

```diff
-  if (national.length <= 3) formatted = `(${national}`;
+  if (national.length < 3) formatted = `(${national}`;
```

### Tests that killed mutants

The table above identifies the failing tests for each mutant. Full scripts are in the submitted test files.

#### T01

`apps.vert_core.tests_final_records.FinalRecordRegressionTests.test_visit_management_uses_visit_clinic_and_preserves_author_on_teammate_edit`

#### T02

`apps.vert_core.tests_frontend_records.FrontendRecordTests.test_upcoming_records_follow_dashboard_visits_and_active_ownerships`

#### T03

`apps.vert_core.tests_metamorphic.RecordMetamorphicTests.test_mr3_clinic_b_visit_leaves_clinic_a_dashboard_unchanged_but_is_found_in_lookup`

#### T04

`apps.vert_core.tests_final_records.FinalRecordRegressionTests.test_admin_can_choose_visit_clinic_and_front_desk_cannot_create_visits`

#### T05

`apps.vert_core.tests_frontend_records.FrontendRecordTests.test_validation_and_relationships_reject_invalid_or_unscoped_writes`

#### T06

`apps.vert_core.tests_metamorphic.RecordMetamorphicTests.test_mr6_request_identity_allows_only_eligible_clinic_and_clinician`

#### T07

`apps.vert_core.tests_final_records.FinalRecordRegressionTests.test_visit_creation_requires_an_approved_active_clinic_and_clinical_reason`

#### T08

`apps.vert_core.tests_frontend_records.FrontendRecordTests.test_front_desk_reads_every_clinic_and_edits_only_owner_information`

#### T09

`apps.vert_core.tests_frontend_records.FrontendRecordTests.test_full_provider_to_owner_workflow_with_signed_medication_selection`

#### T10

`apps.vert_core.tests_final_records.FinalRecordRegressionTests.test_recent_activity_respects_reassigned_clinic_access_and_session_switch`

#### T11

`apps.vert_core.tests_metamorphic.RecordMetamorphicTests.test_mr4_teammate_activity_leaves_personal_recents_unchanged`

#### T12

`apps.vert_core.tests_final_records.FinalRecordRegressionTests.test_dashboard_counts_distinct_recent_clinic_patients_and_reacts_to_status_changes`

#### T13

`apps.vert_core.tests_metamorphic.RecordMetamorphicTests.test_mr7_eligible_local_visit_adds_one_to_upcoming_count`

#### T14

`apps.vert_core.tests_final_records.FinalRecordRegressionTests.test_reproductive_status_validates_create_and_edit_and_preserves_history`

#### T15

`RecordForm.test.jsx > record relationships and historical values MR2 preserves pet matches for an equivalent query`

#### T16

`RecordForm.test.jsx > record relationships and historical values MR1 preserves pet matches for an equivalent query`

#### T17

`RecordForm.test.jsx > record relationships and historical values saves only a selected pet and a vet from the assigned clinic, which is read-only`

#### T18

`RecordForm.test.jsx > record relationships and historical values MR5 swaps sex-specific status choices and keeps shared choices`

#### T19

`App.test.jsx > provider navigation and integration states preserves registration fields on a validation error and confirms a retried request`

#### T20

`App.test.jsx > provider navigation and integration states replaces a stale connection error when the login service becomes reachable`

#### T21

`App.test.jsx > provider navigation and integration states validates login, handles auth failures, and never stores credentials`

#### T22

`FrontendUpdates.test.jsx > pet owner dashboard lets the owner edit their own contact details, without the clinic's notes`

#### T23

`RecordForm.test.jsx > medication name selection keeps the saved name and classification on edit without calling the catalog`

#### T24

`RecordForm.test.jsx > medication name selection passes the signed FDA selection with the name and visit to the save service`

#### T25

`RecordForm.test.jsx > medication name selection saves a manually entered name during a catalog outage`

#### T26

`RecordForm.test.jsx > record relationships and historical values preserves an unknown adoption value when editing other pet fields`

#### T27

`RecordForm.test.jsx > record relationships and historical values requires a clinic when a global administrator can choose multiple clinics`

#### T28

`RecordForm.test.jsx > record relationships and historical values saves the pet first, then uploads a chosen photo for it`

#### T29

`RecordForm.test.jsx > record save confirmation navigates only after an actual saved-record response from the service`

#### T30

`RecordForm.test.jsx > record save confirmation opens edit fields only after a delayed record has populated the draft`

#### T31

`RecordForm.test.jsx > record save confirmation preserves input on a server field error and does not navigate`

#### T32

`RecordForm.test.jsx > record save confirmation rejects an unconfirmed response`

#### T33

`validation.test.js > record input integrity checks confirmation without trimming passwords`

#### T34

`validation.test.js > record input integrity requires identity and validates email without changing input`

#### T35

`Phone.test.jsx > telephone formatting formats or preserves +39 02 123456 as +39 02 123456`

#### T36

`Phone.test.jsx > telephone formatting formats or preserves 26955501009 as 26955501009`

#### T37

`Phone.test.jsx > telephone formatting moves the caret past generated punctuation on Backspace and can clear the whole number`

#### T38

`apps.vert_core.tests_phone.PhoneRecordTests.test_invalid_phone_values_leave_saved_record_intact`

#### T39

`Phone.test.jsx > telephone formatting MR10 typing then backspacing one digit restores the value across separator boundaries`
