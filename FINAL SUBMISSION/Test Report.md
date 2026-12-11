# VERT Test Report

CS 4910 Senior Design · December 11, 2026 · `main` at `012d1502ee5444e4f1b435c3f12d4313c3e1b149`

This report records the tested `main` revision with the MR3 and MR6 test edits and the revised mutation runner. Links for source files that differ on `JakesTest` point to the published `main` revision. The excerpts show the code and tests used in the reported run.

The current results supersede the earlier `JakesTest` results. Test fixtures use fictional data and isolated SQLite, Django's in-memory email backend, and Vitest with jsdom and mocked API responses. Windows, Python 3.11.5, Django 5.2.20, SQLite 3.42.0, Node 24.22.1, pnpm 11.28.7 and Vitest 5.0.3. [Previous testing record](../TESTING_RESULTS.md), [test settings](../vert/frontend_test_settings.py), [Vitest configuration](../frontend/vite.config.js), [traceability matrix](Traceability%20Matrix.md)

## Baselines

| Complete suite | Initial result | Result after source restoration |
| --- | --- | --- |
| Django project discovery | 73 passed, 0 failed | 73 passed, 0 failed |
| Vitest, all files under the configured test glob | 142 passed, 0 failed | 142 passed, 0 failed |

Django includes the clinical API, catalog, and migration tests. Vitest includes all component, API and utility cases discovered by its configured glob. Both full suites ran against every generated mutant in the default runner mode. The exclusions were Playwright's browser/server route-fixture suite and its live/Compose workflows. The Compose Docker daemon was unavailable during setup. PostgreSQL, browser compatibility, live openFDA and hosted deployment remain outside this verification. Frontend lint and build, Django system check and the migration drift check passed.

```powershell
python manage.py test --settings=vert.frontend_test_settings --noinput --verbosity 2
Push-Location frontend
node node_modules/vitest/vitest.mjs run --maxWorkers 1 --testTimeout 15000
Pop-Location
```

## Metamorphic testing

The targeted runs passed **11 of 11** relations. Django ran MR3, MR4, MR6–MR8 and MR11. Vitest ran MR1, MR2, MR5, MR9 and MR10, skipping 26 other cases through the name filter. Each excerpt below is from the source or test named above it. Shared fixture setup follows MR11.

```powershell
python manage.py test apps.vert_core.tests_metamorphic apps.vert_core.tests_phone.PhoneRecordTests.test_mr11_equivalent_formats_keep_canonical_owner_phones --settings=vert.frontend_test_settings --noinput --verbosity 2
Push-Location frontend
node node_modules/vitest/vitest.mjs run src/test/RecordForm.test.jsx src/test/Phone.test.jsx -t MR --maxWorkers 1 --testTimeout 15000
Pop-Location
```

### MR1 — Case-insensitive pet search

**Original.** Type `pepper` in the Visit Pet combobox with Pepper and Fern as authorized choices. **Follow-up.** Type `pEpPeR` with the same options. **Pass.** The exact option list was equal and contained one Pepper match.

**Application source.** The query and searchable text are normalized before matching.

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

**Executed test.** The parameterized script contains MR1 and MR2.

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

**Original.** Type `pepper` in the Visit Pet combobox with Pepper and Fern as authorized choices. **Follow-up.** Type `  pepper  ` with the same options. **Pass.** The exact option list was equal and contained one Pepper match.

**Application source.** The query and searchable text are normalized before matching.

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

**Executed test.** The parameterized script contains MR1 and MR2.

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

### MR3 — Cross-clinic lookup and clinic dashboard

**Original.** Clinic A's veterinarian schedules a local visit. The Visits lookup returns that visit and the veterinarian and front-desk dashboard counts are 1. **Follow-up.** Clinic B's veterinarian schedules a second visit. Clinic A's two users read lookup and dashboard again. **Pass.** Lookup returned both visit IDs for each Clinic A user, while their dashboard rows and counts stayed the same. Clinic B's veterinarian also saw both lookup IDs and a count of 1.

**Application source.** Lookup follows active, readable pets. The dashboard selects the clinic and, for veterinarians, the clinician.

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

**Executed test.** The front-desk comparison directly exercises the clinic filter without a clinician restriction.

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

**Original.** A veterinarian completes a visit and receives their own recent activity record. A same-clinic veterinarian starts with no history. **Follow-up.** The second veterinarian authors a visit for Clover and assigns the first veterinarian as clinician. **Pass.** The second veterinarian received the Clover activity. The first veterinarian's exact list stayed unchanged. This is an API response field. The current dashboard page omits the personal list.

**Application source.** The timestamp used to build personal recent records belongs to the requester as creator or last editor.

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

**Executed test.**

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

**Original.** Select Male and Neutered. **Follow-up.** Switch to Female, choose Intact, and then switch to Unknown. **Pass.** Female replaced Neutered with Spayed and cleared the incompatible selection. Both sexes shared Intact and Unknown, and Intact stayed selected for Unknown.

**Application source.** RecordForm filters status options and clears a status that becomes incompatible.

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

**Executed test.**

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

**Original.** A veterinarian submits a valid visit without clinic or clinician IDs. **Follow-up.** Send the other clinic ID, a front-desk user's clinician ID, and then an eligible same-clinic veterinarian ID in separate requests. **Pass.** The original returned 201 with the provider and clinic assigned. The first two variants returned 400 with the corresponding field error and created no rows. The eligible variant returned 201 and stored the chosen clinician with the original provider as creator.

**Application source.** The provider clinic is fixed at creation. A submitted clinician must belong to the visit clinic's approved veterinarian queryset.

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

**Executed test.**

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

**Original.** Clinic A's veterinarian has one eligible future visit. **Follow-up.** The same veterinarian adds an eligible future visit for another patient. **Pass.** The count rose from 1 to 2 and the resulting IDs were exactly the original and new visit IDs.

**Application source.** The count comes from the serialized, future, open-status visit rows. The clinic and clinician filters appear in MR3.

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

**Executed test.**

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

**Original.** A veterinarian creates a completed visit with clinical fields, an associated owner and a multiline note. **Follow-up.** A teammate retrieves that visit by ID. **Pass.** Both responses preserved the supplied fields and the encounter instant, patient, clinic, clinician and author.

**Application source.** The write persists the supplied fields and the detail read serializes the visit and its relationships.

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

**Executed test.**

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

**Original.** Format `2695550100`. **Follow-up.** Format dotted, padded, hyphenated and already formatted variants. **Pass.** Every input returned `(269) 555-0100`, including the prior output.

**Application source.**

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

**Executed test.**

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

**Original.** Type `269` and `269555` in separate trials. **Follow-up.** Type one more digit and press Backspace in each trial. **Pass.** The displays changed to `(269) 5` and `(269) 555-5`, then returned to `(269` and `(269) 555` respectively.

**Application source.** The Field uses the formatter from MR9 and restores the caret next to the corresponding digit.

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

**Executed test.**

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

**Original.** POST owner contact and emergency contact numbers in compact US and UK formats. **Follow-up.** PATCH the same numbers with spaces and punctuation, then GET the owner and read the persisted row. **Pass.** Responses and stored values agreed on `+12695550100` and `+442079460958`.

**Application source.** Both owner fields go through the same server-side normalizer before create or update.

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

**Executed test.**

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

### Shared test fixtures

<details>
<summary>Show the fixtures for the metamorphic tests</summary>

[frontend/src/test/RecordForm.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/RecordForm.test.jsx)

```jsx
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { AuthContext } from '../context/AuthContext';
import { WorkspaceContext } from '../context/WorkspaceContext';
import RecordForm from '../forms/RecordForm';

function setup(api, {
  kind = 'owner',
  id,
  permissions = { [`${kind}s_create`]: true },
  preview = false,
} = {}) {
  const collection = `${kind}s`;
  const workspaceApi = { options: async () => ({}), ...api };
  render(
    <MemoryRouter initialEntries={[`/${collection}/${id ? `${id}/edit` : 'new'}`]}>
      <AuthContext.Provider value={{ permissions }}>
        <WorkspaceContext.Provider value={{
          api: workspaceApi, prefix: '', preview, can: (permission) => preview || permissions[permission] === true,
        }}>
          <Routes>
            <Route path={`${collection}/${id ? ':id/edit' : 'new'}`} element={<RecordForm kind={kind} />} />
            <Route path={`${collection}/:id`} element={<p>Saved {kind} detail</p>} />
          </Routes>
        </WorkspaceContext.Provider>
      </AuthContext.Provider>
    </MemoryRouter>,
  );
}
```

[frontend/src/test/Phone.test.jsx](../frontend/src/test/Phone.test.jsx)

```jsx
import { useState } from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { Field } from '../components/ui';
import { formDefinitions } from '../forms/fields';
import { formatPhone } from '../utils/phone';

function PhoneInput({ kind = 'owner', name = 'phone', initialValue = '' }) {
  const field = formDefinitions[kind].fields.find((item) => item.name === name);
  const [value, setValue] = useState(initialValue);
  return <Field field={field} value={value} onChange={(_name, next) => setValue(next)} />;
}
```

[apps/vert_core/tests_final_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/tests_final_records.py)

```python
class FinalRecordFixture(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.now = timezone.now().replace(microsecond=0)
        cls.clinic_a = Clinic.objects.create(name="Fictional Clinic A")
        cls.clinic_b = Clinic.objects.create(name="Fictional Clinic B")
        cls.provider_a = account("fixture-a", Profile.Role.VETERINARIAN, clinic=cls.clinic_a)
        cls.teammate = account("fixture-teammate", Profile.Role.CLINIC_STAFF, clinic=cls.clinic_a)
        cls.provider_b = account("fixture-b", Profile.Role.VETERINARIAN, clinic=cls.clinic_b)
        cls.owner_a, cls.pet_a = cls.patient(cls.clinic_a, "Marigold", "Alder", "A123456789")
        _, cls.pet_a2 = cls.patient(cls.clinic_a, "Clover", "Briar", "A987654321")
        _, cls.pet_b = cls.patient(cls.clinic_b, "Marigold", "Cedar", "B123456789")

    @staticmethod
    def patient(clinic, name, last_name, microchip):
        owner = Owner.objects.create(clinic=clinic, first_name="Fictional", last_name=last_name)
        pet = Pet.objects.create(
            clinic=clinic, name=name, species=Pet.Species.DOG, microchip_status=Pet.Microchip.YES,
            microchip_id=microchip,
        )
        PetOwnership.objects.create(pet=pet, owner=owner, is_primary=True)
        return owner, pet

    def write(self, method, path, payload):
        return getattr(self.client, method)(API + path, payload, content_type="application/json")

    def get_data(self, path):
        response = self.client.get(API + path)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def visit_payload(self, pet, **fields):
        return {
            "pet_id": pet.pk, "reason": "Fictional checkup", "status": Visit.Status.SCHEDULED,
            "occurred_at": (self.now + timedelta(days=2)).isoformat(), **fields,
        }

    def create_visit(self, pet, **fields):
        response = self.write("post", "visits/", self.visit_payload(pet, **fields))
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()
```

[apps/vert_core/tests_phone.py](../apps/vert_core/tests_phone.py)

```python
from django.test import TestCase

from .models import Clinic, Owner, Profile
from .tests_frontend_records import API, account


class PhoneRecordTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.clinic = Clinic.objects.create(name="Fictional Phone Clinic")
        cls.provider = account("phone-provider", Profile.Role.VETERINARIAN, clinic=cls.clinic)
        cls.admin = account("phone-admin", Profile.Role.ADMIN)

    def write(self, method, path, payload):
        return getattr(self.client, method)(API + path, payload, content_type="application/json")
```

</details>

## Mutation testing

**16 killed, 0 survived, 0 invalid, 0 timed out.** Score 100.0% (16/16 conclusive mutants).

One mutation was applied at a time in each temporary source snapshot. Both unfiltered suites were invoked for each generated mutant. A kill required an identified failing case and complete execution in both suites. A survivor required both suites to pass. Invalid sites, incomplete execution and timeouts were recorded separately. The 180-second limit applies to each suite invocation. [Mutation runner and definitions](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/scripts/mutation_test.py)

M01 replaces the obsolete clinic filter in `Access.visits()`. Provider lookup intentionally spans clinics. The replacement removes the clinic filter from the dashboard's visit queryset, which preserves the original clinic-scope fault. M02 replaces the removed `write_visit()` self-only check. The current `visit_clinician()` mutation skips validation of a supplied clinician and returns the requesting user. M03–M16 matched current source exactly once each and kept their original code changes. M05, M07 and M08 have more precise operator labels. The two superseded definitions generated no mutants and their IDs were retained for the replacements.

```powershell
python scripts/mutation_test.py --timeout 180
python scripts/mutation_test.py --timeout 180 --output .backend-test/mutation-m10-retry.json --mutants M10
python scripts/mutation_test.py --timeout 180 --output .backend-test/mutation-m11-m16.json --mutants M11 M12 M13 M14 M15 M16
```

M01–M09 completed in the initial run. The first M10 Vitest invocation reported 15 failures across 113 of 142 cases and was classified as invalid due to incomplete execution. The initial session stopped during M11. The temporary copy of that file was restored byte-for-byte and both suites passed again on that copy. M10 was rerun in a fresh snapshot and finished with the result shown below. M11–M16 ran in a second fresh snapshot. Both reruns used the same full suites, with passing baselines and restored-source runs.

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

Original and snapshot target files matched by SHA-256 after the run. The complete Django and Vitest suites passed again on restored source. Production source in the submission checkout was unchanged.

### Application source and generated mutations

Each excerpt shows the actual source in context. Removed lines are prefixed with `-` and replacement lines with `+`.

#### M01

[apps/vert_core/frontend_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_records.py) · `dashboard`

```diff
--- a/apps/vert_core/frontend_records.py
+++ b/apps/vert_core/frontend_records.py
@@ -265,7 +265,6 @@
     # its patients and their owners, and upcoming visits (a vet's own; the whole clinic's for front desk).
     if assignment.clinic_id is not None and not assignment.is_admin:
         pets = pets.filter(clinic_id=assignment.clinic_id)
-        visits = visits.filter(clinic_id=assignment.clinic_id)
         medications = medications.filter(pet__clinic_id=assignment.clinic_id)
         owners = owners.filter(clinic_id=assignment.clinic_id)  # a pet's owners are always at the pet's clinic
         upcoming = visits.filter(clinician_id=request.user.pk) if assignment.is_vet else visits
```

#### M02

[apps/vert_core/frontend_api.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_api.py) · `visit_clinician`

```diff
--- a/apps/vert_core/frontend_api.py
+++ b/apps/vert_core/frontend_api.py
@@ -379,7 +379,7 @@
         if vets.filter(pk=request.user.pk).exists():
             return request.user
         raise shapes.error("clinician_id", "Choose the veterinarian for this visit.")
-    return shapes.related(body, "clinician_id", vets)
+    return request.user
 
 def write_visit(request, body, row):
     shapes.refuse_unknown(body, VISIT_FIELDS)
```

#### M03

[apps/vert_core/frontend_api.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_api.py) · `endpoint.checked`

```diff
--- a/apps/vert_core/frontend_api.py
+++ b/apps/vert_core/frontend_api.py
@@ -50,7 +50,7 @@
             if request.method == "GET":
                 allowed = access.can_read(request, resource)
             else:
-                allowed = access.can_write(request, resource)
+                allowed = True
             if not allowed:
                 return forbidden()
             return view(request, *args, **kwargs)
```

#### M04

[apps/vert_core/frontend_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_records.py) · `personal_recent_records`

```diff
--- a/apps/vert_core/frontend_records.py
+++ b/apps/vert_core/frontend_records.py
@@ -303,7 +303,7 @@
 
 def personal_recent_records(request, pets, visits, medications, summaries, cutoff):
     # The current audit fields can attribute creation and the latest edit independently.
-    activity_at = Case(When(updated_by=request.user, then="updated_at"), When(created_by=request.user, then="created_at"))
+    activity_at = Case(When(updated_by__isnull=False, then="updated_at"), When(created_by=request.user, then="created_at"))
     last_visit = visits.filter(pet_id=OuterRef("pk")).annotate(activity_at=activity_at).filter(
         activity_at__gt=cutoff,
     ).order_by("-activity_at", "-pk")
```

#### M05

[apps/vert_core/frontend_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_records.py) · `dashboard`

```diff
--- a/apps/vert_core/frontend_records.py
+++ b/apps/vert_core/frontend_records.py
@@ -292,7 +292,7 @@
     return {
         "patients": list(patient_summaries.values()),
         "upcoming_visits": upcoming_visits,
-        "upcoming_visit_count": len(upcoming_visits),
+        "upcoming_visit_count": len(upcoming_visits) + 1,
         "upcoming_pets": [pet for pet in patient_summaries.values() if pet["id"] in upcoming_pet_ids],
         "upcoming_owners": [owner for owner in owners if owner["id"] in upcoming_owner_ids],
         "recent_record_count": recent_count,
```

#### M06

[apps/vert_core/models.py](../apps/vert_core/models.py) · `Pet.clean`

```diff
--- a/apps/vert_core/models.py
+++ b/apps/vert_core/models.py
@@ -212,7 +212,7 @@
 
     def clean(self):
         super().clean()
-        if self.reproductive_status in self.Reproductive.for_sex(self.sex):
+        if self.reproductive_status in self.Reproductive.values:
             return
         # Earlier versions accepted sex and reproductive status independently.
         # Preserve an unchanged historical pair when another field is edited.
```

#### M07

[frontend/src/components/PetCombobox.jsx](../frontend/src/components/PetCombobox.jsx) · `PetCombobox`

```diff
--- a/frontend/src/components/PetCombobox.jsx
+++ b/frontend/src/components/PetCombobox.jsx
@@ -8,7 +8,7 @@
   const activeOption = useRef(null);
   const listId = `${inputAttributes.id}-options`;
   const selected = pets.find((pet) => String(pet.id) === String(value));
-  const term = query?.trim().toLowerCase() ?? '';
+  const term = query?.toLowerCase() ?? '';
   const matches = pets.filter((pet) => lookupText(pet).includes(term));
   const active = open ? matches[activeIndex] : undefined;
 
```

#### M08

[frontend/src/components/PetCombobox.jsx](../frontend/src/components/PetCombobox.jsx) · `PetCombobox`

```diff
--- a/frontend/src/components/PetCombobox.jsx
+++ b/frontend/src/components/PetCombobox.jsx
@@ -8,7 +8,7 @@
   const activeOption = useRef(null);
   const listId = `${inputAttributes.id}-options`;
   const selected = pets.find((pet) => String(pet.id) === String(value));
-  const term = query?.trim().toLowerCase() ?? '';
+  const term = query?.trim() ?? '';
   const matches = pets.filter((pet) => lookupText(pet).includes(term));
   const active = open ? matches[activeIndex] : undefined;
 
```

#### M09

[frontend/src/utils/validation.js](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/utils/validation.js) · `validReproductiveStatus`

```diff
--- a/frontend/src/utils/validation.js
+++ b/frontend/src/utils/validation.js
@@ -8,7 +8,7 @@
 export function validReproductiveStatus(sex, status) {
   return !status || status === 'intact' || status === 'unknown' ||
     (sex === 'male' && status === 'neutered') ||
-    (sex === 'female' && status === 'spayed');
+    (sex === 'female' || status === 'spayed');
 }
 
 export function validate(fields, values) {
```

#### M10

[frontend/src/utils/validation.js](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/utils/validation.js) · `validate`

```diff
--- a/frontend/src/utils/validation.js
+++ b/frontend/src/utils/validation.js
@@ -26,7 +26,7 @@
     const text = typeof value === 'string' ? value.trim() : value;
     if (
       field.required &&
-      (text === '' || text === null || text === undefined)
+      (text !== '' || text === null || text === undefined)
     ) {
       errors[field.name] = `${field.label} is required.`;
       continue;
```

#### M11

[apps/vert_core/frontend_api.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/frontend_api.py) · `write_visit`

```diff
--- a/apps/vert_core/frontend_api.py
+++ b/apps/vert_core/frontend_api.py
@@ -394,7 +394,7 @@
         if assignment.is_admin:
             values["clinic"] = clinic_for_new_record(request, body)
         else:
-            if body.get("clinic_id") is not None:
+            if body.get("clinic_id") is None:
                 fixed_association(body, "clinic_id", assignment.clinic_id)
             values["clinic"] = shapes.related({"clinic_id": assignment.clinic_id}, "clinic_id", assignment.home_clinics())
         values["clinician"] = visit_clinician(request, body, values["clinic"])
```

#### M12

[frontend/src/utils/phone.js](../frontend/src/utils/phone.js) · `formatPhone`

```diff
--- a/frontend/src/utils/phone.js
+++ b/frontend/src/utils/phone.js
@@ -2,7 +2,7 @@
   const text = String(raw ?? '');
   const start = text.trimStart();
   // Leave foreign numbers and invalid input available for server validation.
-  if (start.startsWith('+') && !start.startsWith('+1')) return text;
+  if (start.startsWith('+') && !start.startsWith('+')) return text;
   if (!/^\+?[0-9\s().-]*$/.test(start)) return text;
 
   const digits = start.replace(/\D/g, '');
```

#### M13

[frontend/src/utils/phone.js](../frontend/src/utils/phone.js) · `formatPhone`

```diff
--- a/frontend/src/utils/phone.js
+++ b/frontend/src/utils/phone.js
@@ -8,7 +8,7 @@
   const digits = start.replace(/\D/g, '');
   const prefix = start.startsWith('+1') ? '+1' : digits.startsWith('1') ? '1' : '';
   const national = prefix ? digits.slice(1) : digits;
-  if (national.length > 10) return text;
+  if (national.length > 10) return national.slice(0, 10);
   if (!national) return prefix;
 
   let formatted;
```

#### M14

[frontend/src/components/ui.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/components/ui.jsx) · `formatPhoneInput`

```diff
--- a/frontend/src/components/ui.jsx
+++ b/frontend/src/components/ui.jsx
@@ -128,7 +128,6 @@
   const previousDigit = [...formatted.matchAll(/\d/g)][digitsBeforeCaret - 1];
   const caret = previousDigit ? previousDigit.index + 1 : 0;
   input.value = formatted;
-  input.setSelectionRange(caret, caret);
   return formatted;
 }
 
```

#### M15

[apps/vert_core/normalize.py](../apps/vert_core/normalize.py) · `normalize_phone`

```diff
--- a/apps/vert_core/normalize.py
+++ b/apps/vert_core/normalize.py
@@ -14,7 +14,7 @@
     if text == "":
         return ""
     if text.startswith("+1"):  # +1 numbers: exactly 10 digits, and the area code never starts with 0 or 1
-        if re.fullmatch(r"\+1[2-9][0-9]{9}", text):
+        if re.fullmatch(r"\+1[0-9][0-9]{9}", text):
             return text
     elif re.fullmatch(r"\+[1-9][0-9]{7,14}", text):
         return text
```

#### M16

[frontend/src/utils/phone.js](../frontend/src/utils/phone.js) · `formatPhone`

```diff
--- a/frontend/src/utils/phone.js
+++ b/frontend/src/utils/phone.js
@@ -12,7 +12,7 @@
   if (!national) return prefix;
 
   let formatted;
-  if (national.length <= 3) formatted = `(${national}`;
+  if (national.length < 3) formatted = `(${national}`;
   else if (national.length <= 6) formatted = `(${national.slice(0, 3)}) ${national.slice(3)}`;
   else formatted = `(${national.slice(0, 3)}) ${national.slice(3, 6)}-${national.slice(6)}`;
   return prefix ? `${prefix} ${formatted}` : formatted;
```

### Tests that killed mutants

The IDs above identify all distinct failing cases reported by the runners. Exact test bodies appear below or under their metamorphic relation. Parameterized tests include their source inputs.

#### T01

`apps.vert_core.tests_final_records.FinalRecordRegressionTests.test_visit_management_uses_visit_clinic_and_preserves_author_on_teammate_edit`

<details>
<summary>Show test script</summary>

[apps/vert_core/tests_final_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/tests_final_records.py)

```python
    def test_visit_management_uses_visit_clinic_and_preserves_author_on_teammate_edit(self):
        self.client.force_login(self.provider_a)
        local = self.create_visit(self.pet_a)
        outside = Visit.objects.create(
            pet=self.pet_a, clinic=self.clinic_b, clinician=self.provider_b,
            occurred_at=self.now + timedelta(days=2), reason="Other clinic fixture",
        )
        # Front desk looks up every clinic's visits, sees its own clinic's upcoming visits, and changes none.
        self.client.force_login(self.teammate)
        self.assertEqual({visit["id"] for visit in self.get_data("visits/")}, {local["id"], outside.pk})
        self.assertEqual([visit["id"] for visit in self.get_data("dashboard/")["upcoming_visits"]], [local["id"]])
        outside_path = f"visits/{outside.pk}/"
        local_path = f"visits/{local['id']}/"
        self.assertEqual(self.client.get(API + outside_path).status_code, 200)
        for path in (outside_path, local_path):
            with self.subTest(front_desk=path):
                self.assertEqual(self.write("patch", path, {"notes": "Front desk fixture"}).status_code, 403)
                self.assertEqual(self.write("delete", path, {}).status_code, 403)
        # A vet can read another clinic's visit but not change or archive it.
        self.client.force_login(self.provider_a)
        self.assertFalse(self.get_data(outside_path)["permissions"]["update"])
        self.assertEqual(self.write("patch", outside_path, {"notes": "Outside clinic fixture"}).status_code, 403)
        self.assertEqual(self.write("delete", outside_path, {}).status_code, 403)
        outside.refresh_from_db()
        self.assertEqual(outside.notes, "")
        self.assertIsNone(outside.archived_at)

        # A second vet at the same clinic edits the visit; the author stays the first vet.
        colleague = account("fixture-a-colleague", Profile.Role.VETERINARIAN, clinic=self.clinic_a)
        self.client.force_login(colleague)
        refused = self.write("patch", local_path, {"clinician_id": colleague.pk})
        self.assertEqual(refused.status_code, 400, refused.content)
        self.assertEqual(set(refused.json()["errors"]), {"clinician_id"})
        edit = self.write("patch", local_path, {"notes": "Fictional teammate update"})
        self.assertEqual(edit.status_code, 200, edit.content)
        self.assertEqual(edit.json()["author"], self.provider_a.username)
        self.assertEqual(edit.json()["clinician_id"], self.provider_a.pk)
        visit = Visit.objects.get(pk=local["id"])
        self.assertEqual(visit.created_by_id, self.provider_a.pk)
        self.assertEqual(visit.updated_by_id, colleague.pk)
```

</details>

#### T02

`apps.vert_core.tests_frontend_records.FrontendRecordTests.test_upcoming_records_follow_dashboard_visits_and_active_ownerships`

<details>
<summary>Show test script</summary>

[apps/vert_core/tests_frontend_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/tests_frontend_records.py)

```python
    def test_upcoming_records_follow_dashboard_visits_and_active_ownerships(self):
        now = timezone.now()
        future = now + timedelta(days=1)
        owner = Owner.objects.create(clinic=self.clinic, first_name="Pat", last_name="Park")
        co_owner = Owner.objects.create(clinic=self.clinic, first_name="Sam", last_name="Park")
        former_owner = Owner.objects.create(clinic=self.clinic, first_name="Alex", last_name="Park")
        pepper = Pet.objects.create(clinic=self.clinic, name="Pepper", species=Pet.Species.DOG)
        scout = Pet.objects.create(clinic=self.clinic, name="Scout", species=Pet.Species.DOG)
        PetOwnership.objects.create(pet=pepper, owner=owner, is_primary=True)
        PetOwnership.objects.create(pet=pepper, owner=co_owner)
        PetOwnership.objects.create(pet=pepper, owner=former_owner, archived_at=now)
        PetOwnership.objects.create(pet=pepper, owner=self.other_owner)
        PetOwnership.objects.create(pet=scout, owner=owner, is_primary=True)
        # Scout still appears even after five earlier visits for Pepper.
        pepper_visits = [
            Visit.objects.create(pet=pepper, clinic=self.clinic, occurred_at=future, reason="Exam", status=status)
            for status in (Visit.Status.SCHEDULED, Visit.Status.CHECKED_IN) * 3
        ]
        last = Visit.objects.create(
            pet=scout, clinic=self.clinic, occurred_at=future, reason="Exam", status=Visit.Status.IN_PROGRESS,
        )
        unrelated = Pet.objects.create(clinic=self.clinic, name="Rex", species=Pet.Species.DOG)
        PetOwnership.objects.create(pet=unrelated, owner=former_owner, is_primary=True)
        Visit.objects.create(pet=unrelated, clinic=self.clinic, occurred_at=now - timedelta(days=1), reason="Past exam")
        for status in (Visit.Status.CANCELLED, Visit.Status.COMPLETED):
            Visit.objects.create(pet=unrelated, clinic=self.clinic, occurred_at=future, reason="Exam", status=status)
        Visit.objects.create(pet=unrelated, clinic=self.clinic, occurred_at=future, reason="Exam", archived_at=now)
        Visit.objects.create(pet=self.other_pet, clinic=self.other_clinic, occurred_at=future, reason="Exam")

        # Front desk sees every upcoming visit at their clinic (a vet sees only the visits assigned to them).
        self.client.force_login(self.staff)
        dashboard = self.client.get(API + "dashboard/").json()
        self.assertEqual([row["id"] for row in dashboard["upcoming_visits"]], [v.pk for v in pepper_visits] + [last.pk])
        self.assertEqual([row["id"] for row in dashboard["upcoming_pets"]], [pepper.pk, scout.pk])
        self.assertEqual([row["id"] for row in dashboard["upcoming_owners"]], [owner.pk, co_owner.pk])

        Visit.objects.filter(pk__in=[v.pk for v in pepper_visits]).update(status=Visit.Status.CANCELLED)
        dashboard = self.client.get(API + "dashboard/").json()
        self.assertEqual([row["id"] for row in dashboard["upcoming_pets"]], [scout.pk])
        self.assertEqual([row["id"] for row in dashboard["upcoming_owners"]], [owner.pk])

        Visit.objects.filter(pk=last.pk).update(status=Visit.Status.COMPLETED)
        dashboard = self.client.get(API + "dashboard/").json()
        for key in ("upcoming_visits", "upcoming_pets", "upcoming_owners"):
            self.assertEqual(dashboard[key], [])
```

</details>

#### T03

`apps.vert_core.tests_metamorphic.RecordMetamorphicTests.test_mr3_clinic_b_visit_leaves_clinic_a_dashboard_unchanged_but_is_found_in_lookup`

[Executed test script in MR3](#mr3--cross-clinic-lookup-and-clinic-dashboard)

#### T04

`apps.vert_core.tests_final_records.FinalRecordRegressionTests.test_admin_can_choose_visit_clinic_and_front_desk_cannot_create_visits`

<details>
<summary>Show test script</summary>

[apps/vert_core/tests_final_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/tests_final_records.py)

```python
    def test_admin_can_choose_visit_clinic_and_front_desk_cannot_create_visits(self):
        self.client.force_login(self.teammate)
        self.assertFalse(self.get_data("options/")["clinicians"])
        for fields in ({}, {"clinician_id": self.provider_a.pk}):
            with self.subTest(fields=fields):
                refused = self.write("post", "visits/", self.visit_payload(self.pet_a, **fields))
                self.assertEqual(refused.status_code, 403, refused.content)
        self.assertFalse(Visit.objects.exists())

        admin = account("fixture-admin", Profile.Role.ADMIN)
        self.client.force_login(admin)
        refused = self.write("post", "visits/", self.visit_payload(
            self.pet_b, clinic_id=self.clinic_b.pk, clinician_id=self.provider_a.pk))
        self.assertEqual(set(refused.json()["errors"]), {"clinician_id"})
        admin_visit = self.create_visit(self.pet_b, clinic_id=self.clinic_b.pk, clinician_id=self.provider_b.pk)
        self.assertEqual(admin_visit["clinic_id"], self.clinic_b.pk)
        self.assertEqual(admin_visit["clinician_id"], self.provider_b.pk)

        Clinic.objects.filter(pk=self.clinic_a.pk).update(archived_at=self.now)
        self.assertEqual(self.get_data("options/")["visit_assignment"]["clinic_id"], self.clinic_b.pk)
        Clinic.objects.filter(pk=self.clinic_b.pk).update(archived_at=self.now)
        self.assertIsNone(self.get_data("options/")["visit_assignment"])
        denied = self.write("post", "visits/", self.visit_payload(self.pet_b))
        self.assertEqual(denied.status_code, 403, denied.content)
        self.assertEqual(Visit.objects.count(), 1)
```

</details>

#### T05

`apps.vert_core.tests_frontend_records.FrontendRecordTests.test_validation_and_relationships_reject_invalid_or_unscoped_writes`

<details>
<summary>Show test script</summary>

[apps/vert_core/tests_frontend_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/tests_frontend_records.py)

```python
    def test_validation_and_relationships_reject_invalid_or_unscoped_writes(self):
        self.client.force_login(self.provider)
        self.assertEqual(self.json_write("post", "owners/", {"first_name": "Pat"}).status_code, 400)
        self.assertEqual(self.json_write("post", "owners/", {
            "first_name": "Pat", "last_name": "Taylor", "phone": "unknown",
        }).json()["errors"].keys(), {"phone"})
        self.assertEqual(self.json_write("post", "owners/", {
            "first_name": "Pat", "last_name": "Taylor", "clinic_id": self.other_clinic.pk,
        }).json()["errors"].keys(), {"clinic_id"})
        owner = self.create_owner()
        pet = self.create_pet(owner)
        self.assertEqual(self.json_write("patch", f"pets/{pet['id']}/", {
            "microchip_id": "short",
        }).json()["errors"].keys(), {"microchip_id"})
        self.assertEqual(self.json_write("patch", f"pets/{pet['id']}/", {
            "critical": {"allergies": {"state": "recorded", "text": ""}},
        }).json()["errors"].keys(), {"allergies"})
        self.assertEqual(self.json_write("post", "pets/", {
            "name": "Unscoped", "species": "dog", "owner_id": self.other_owner.pk,
        }).json()["errors"].keys(), {"owner_id"})
        visit = Visit.objects.create(
            pet=self.other_pet, clinic=self.other_clinic, clinician=self.other_provider,
            reason="Other clinic", occurred_at=timezone.now(),
        )
        payload = {"pet_id": pet["id"], "name": "Manual", "directions": "Test directions"}
        self.assertEqual(self.json_write("post", "medications/", {
            **payload, "visit_id": visit.pk,
        }).json()["errors"].keys(), {"visit_id"})
        self.assertEqual(self.json_write("post", "medications/", {
            **payload, "catalog_id": "tampered",
        }).json()["errors"].keys(), {"name"})
        self.assertEqual(self.json_write("post", "medications/", {
            **payload, "clinical_attention": "ROUTINE",
        }).status_code, 400)
        self.assertEqual(self.json_write("post", "visits/", {
            "pet_id": pet["id"], "clinic_id": self.clinic.pk, "clinician_id": self.other_provider.pk,
            "reason": "Checkup", "occurred_at": timezone.now().isoformat(),
        }).json()["errors"].keys(), {"clinician_id"})
        self.assertEqual(self.json_write("post", "visits/", {
            "pet_id": pet["id"], "clinic_id": self.clinic.pk, "reason": "Checkup",
            "occurred_at": "2026-01-01T13:30",
        }).json()["errors"].keys(), {"occurred_at"})
        # Another clinic's patient can be looked up and edited, but not archived or given a visit.
        other = self.client.get(f"{API}pets/{self.other_pet.pk}/")
        self.assertEqual(other.status_code, 200)
        self.assertEqual(other.json()["permissions"], {"update": True, "edit": True, "archive": False})
        self.assertFalse(other.json()["can_add_visit"])
        self.assertTrue(self.client.get(f"{API}pets/{pet['id']}/").json()["can_add_visit"])
        self.assertEqual(self.json_write("delete", f"pets/{self.other_pet.pk}/").status_code, 403)
        self.assertFalse(Medication.objects.exists())
```

</details>

#### T06

`apps.vert_core.tests_metamorphic.RecordMetamorphicTests.test_mr6_request_identity_allows_only_eligible_clinic_and_clinician`

[Executed test script in MR6](#mr6--visit-clinic-and-clinician-assignment)

#### T07

`apps.vert_core.tests_final_records.FinalRecordRegressionTests.test_visit_creation_requires_an_approved_active_clinic_and_clinical_reason`

<details>
<summary>Show test script</summary>

[apps/vert_core/tests_final_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/tests_final_records.py)

```python
    def test_visit_creation_requires_an_approved_active_clinic_and_clinical_reason(self):
        pending = account("fixture-pending", Profile.Role.VETERINARIAN, clinic=self.clinic_a, approved=False)
        unassigned = account("fixture-unassigned", Profile.Role.VETERINARIAN)
        for user in (pending, unassigned):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                denied = self.write("post", "visits/", self.visit_payload(self.pet_a))
                self.assertEqual(denied.status_code, 403, denied.content)

        self.client.force_login(self.provider_a)
        incomplete = self.visit_payload(self.pet_a)
        del incomplete["reason"]
        denied = self.write("post", "visits/", incomplete)
        self.assertEqual(denied.status_code, 400, denied.content)
        self.assertEqual(set(denied.json()["errors"]), {"presenting_concern"})
        self.clinic_a.archived_at = self.now
        self.clinic_a.save(update_fields=["archived_at"])
        denied = self.write("post", "visits/", self.visit_payload(self.pet_a))
        self.assertEqual(denied.status_code, 403, denied.content)
        self.assertFalse(Visit.objects.exists())
```

</details>

#### T08

`apps.vert_core.tests_frontend_records.FrontendRecordTests.test_front_desk_reads_every_clinic_and_edits_only_owner_information`

<details>
<summary>Show test script</summary>

[apps/vert_core/tests_frontend_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/tests_frontend_records.py)

```python
    def test_front_desk_reads_every_clinic_and_edits_only_owner_information(self):
        self.client.force_login(self.provider)
        pet = self.create_pet(self.create_owner())
        self.client.force_login(self.staff)
        created = self.json_write("post", "owners/", {"first_name": "Front", "last_name": "Desk", "phone": "(269) 555-0199"})
        self.assertEqual(created.status_code, 201, created.content)
        owner = created.json()
        self.assertEqual(self.json_write("patch", f"owners/{owner['id']}/", {"notes": "Desk note"}).status_code, 200)
        other_owner_path = f"owners/{self.other_owner.pk}/"
        self.assertEqual(self.json_write("patch", other_owner_path, {"notes": "Desk note"}).status_code, 200)
        self.assertEqual(self.client.get(f"{API}pets/{self.other_pet.pk}/").status_code, 200)
        self.assertFalse(self.client.get(f"{API}pets/{pet['id']}/").json()["permissions"]["update"])
        for method, path, body in (
            ("post", "pets/", {"owner_id": owner["id"], "name": "Desk pet", "species": "dog"}),
            ("patch", f"pets/{pet['id']}/", {"notes": "Desk edit"}),
            ("delete", f"pets/{pet['id']}/", {}),
            ("delete", f"owners/{owner['id']}/", {}),
            ("post", "medications/", {"pet_id": pet["id"], "name": "Desk", "directions": "Desk"}),
            ("post", "visits/", {"pet_id": pet["id"], "reason": "Desk", "occurred_at": timezone.now().isoformat()}),
        ):
            with self.subTest(method=method, path=path):
                self.assertEqual(self.json_write(method, path, body).status_code, 403)
        self.assertIsNone(Owner.objects.get(pk=owner["id"]).archived_at)
        self.assertFalse(Pet.objects.filter(name="Desk pet").exists())
```

</details>

#### T09

`apps.vert_core.tests_frontend_records.FrontendRecordTests.test_full_provider_to_owner_workflow_with_signed_medication_selection`

<details>
<summary>Show test script</summary>

[apps/vert_core/tests_frontend_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/tests_frontend_records.py)

```python
    def test_full_provider_to_owner_workflow_with_signed_medication_selection(self):
        provider, csrf = self.signed_in(self.provider)
        owner = self.create_owner(client=provider, csrf=csrf)
        pet = self.create_pet(owner, client=provider, csrf=csrf)
        self.assertEqual(owner["phone"], "+12695550100")
        self.assertEqual(owner["email"], "pat@example.test")
        self.assertEqual(pet["microchip_status"], "yes")
        self.assertEqual(pet["microchip_id"], "12345ABCDE")
        self.assertEqual(pet["reproductive_status_label"], "Spayed")
        self.assertIsNone(pet["date_of_birth"])
        self.assertEqual(pet["critical"]["allergies"]["text"], "Pollen\nDust")
        self.assertTrue(PetOwnership.objects.get(pet_id=pet["id"], owner_id=owner["id"]).is_primary)

        visit_response = self.json_write("post", "visits/", {
            "pet_id": pet["id"], "clinic_id": self.clinic.pk, "clinician_id": self.provider.pk,
            "brought_in_by_id": owner["id"],
            "entry_type": "checkup", "status": "completed", "occurred_at": timezone.now().isoformat(),
            "presenting_concern": "Annual checkup", "examination_findings": "Alert",
            "diagnostic_results": "Reviewed", "assessment": "Documented",
            "treatment": "No changes recorded", "follow_up": "Call to schedule", "notes": "Fictional test",
        }, client=provider, csrf=csrf)
        self.assertEqual(visit_response.status_code, 201, visit_response.content)
        visit = visit_response.json()
        self.assertEqual(visit["reason"], "Annual checkup")
        self.assertEqual(visit["author"], self.provider.username)
        scheduled = self.json_write("post", "visits/", {
            "pet_id": pet["id"], "clinic_id": self.clinic.pk, "clinician_id": self.provider.pk,
            "entry_type": "procedure", "status": "scheduled",
            "occurred_at": (timezone.now() + timedelta(days=7)).isoformat(),
            "reason": "Upcoming procedure",
        }, client=provider, csrf=csrf)
        self.assertEqual(scheduled.status_code, 201, scheduled.content)

        selection = {
            "name": "Sample veterinary medication", "active_ingredient": "Test ingredient",
            "fda_application_number": "000-000", "catalog_source": "openfda",
            "catalog_reference": "fictional-source-reference",
        }
        with patch("apps.medication_catalog.openfda.search", return_value=[selection]):
            search = provider.get("/api/medications/catalog/", {"q": "Sample veterinary"})
        self.assertEqual(search.status_code, 200, search.content)
        result = search.json()["results"][0]
        with patch("apps.medication_catalog.openfda.search", side_effect=AssertionError("Unexpected lookup")):
            saved = self.json_write("post", "medications/", {
                "pet_id": pet["id"], "visit_id": visit["id"], "catalog_id": result["id"],
                "directions": "Fictional clinician-entered directions", "status": "active",
            }, client=provider, csrf=csrf)
        self.assertEqual(saved.status_code, 201, saved.content)
        medication = saved.json()
        self.assertEqual(medication["name"], selection["name"])
        self.assertEqual(medication["active_ingredient"], selection["active_ingredient"])
        self.assertEqual(medication["catalog_source"], "openfda")
        self.assertEqual(medication["fda_application_number"], selection["fda_application_number"])
        self.assertEqual(medication["clinical_attention"], Medication.ClinicalAttention.NOT_REVIEWED)

        fresh, _ = self.signed_in(self.provider)
        refreshed = fresh.get(f"{API}pets/{pet['id']}/").json()
        self.assertEqual(refreshed["medications"][0]["id"], medication["id"])
        self.assertEqual(refreshed["weight_lbs"], "24.50")
        self.assertEqual(refreshed["reproductive_status"], "spayed")
        detail = fresh.get(f"{API}visits/{visit['id']}/").json()
        self.assertEqual(detail["diagnostic_results"], "Reviewed")
        self.assertEqual(detail["brought_in_by_id"], owner["id"])
        self.assertEqual(detail["medications"][0]["id"], medication["id"])
        dashboard = fresh.get(API + "dashboard/").json()
        self.assertEqual([p["id"] for p in dashboard["patients"]], [pet["id"]])
        self.assertEqual([o["id"] for o in dashboard["owners"]], [owner["id"]])
        self.assertEqual([v["id"] for v in dashboard["upcoming_visits"]], [scheduled.json()["id"]])
        self.assertEqual(dashboard["upcoming_visit_count"], 1)
        self.assertEqual(dashboard["recent_record_count"], 1)
        self.assertEqual([p["id"] for p in dashboard["recent_records"]], [pet["id"]])
        self.assertEqual(dashboard["recent_records"][0]["record_kind"], "medication")
        self.assertEqual(dashboard["recent_records"][0]["record_id"], medication["id"])
        activity = dashboard["recent_records"][0]["latest_clinical_activity"]
        self.assertEqual(activity["name"], medication["name"])
        self.assertIsNotNone(activity["date"])
        with patch("apps.medication_catalog.openfda.search", side_effect=AssertionError("Unexpected lookup")):
            edited = self.json_write("patch", f"medications/{medication['id']}/", {
                "name": medication["name"], "status": "inactive", "updated_at": medication["updated_at"],
            }, client=provider, csrf=csrf)
        self.assertEqual(edited.status_code, 200, edited.content)
        self.assertEqual(edited.json()["catalog_reference"], selection["catalog_reference"])
        self.assertFalse(edited.json()["active"])

        Owner.objects.filter(pk=owner["id"]).update(user=self.owner_account)
        owner_client, owner_csrf = self.signed_in(self.owner_account)
        self.assertEqual(owner_client.get(f"{API}pets/{pet['id']}/").status_code, 200)
        self.assertEqual(owner_client.get(f"{API}medications/{medication['id']}/").status_code, 200)
        self.assertEqual(owner_client.get(f"{API}owners/{owner['id']}/").status_code, 200)
        self.assertEqual(owner_client.get(f"{API}owners/{self.other_owner.pk}/").status_code, 404)
        self.assertEqual(owner_client.get(f"{API}pets/{self.other_pet.pk}/").status_code, 404)
        self.assertEqual(self.json_write("patch", f"visits/{visit['id']}/", {"notes": "unauthorized"},
                                        client=owner_client, csrf=owner_csrf).status_code, 403)
        self.assertEqual(self.json_write("delete", f"medications/{medication['id']}/",
                                        client=owner_client, csrf=owner_csrf).status_code, 403)
        self.assertEqual(self.json_write("post", "pets/", {"name": "unauthorized"},
                                        client=owner_client, csrf=owner_csrf).status_code, 403)
```

</details>

#### T10

`apps.vert_core.tests_final_records.FinalRecordRegressionTests.test_recent_activity_respects_reassigned_clinic_access_and_session_switch`

<details>
<summary>Show test script</summary>

[apps/vert_core/tests_final_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/tests_final_records.py)

```python
    def test_recent_activity_respects_reassigned_clinic_access_and_session_switch(self):
        self.client.force_login(self.provider_a)
        visit = self.create_visit(self.pet_a, status="completed", occurred_at=self.now.isoformat())
        own = self.get_data("dashboard/")["recent_records"]
        self.assertEqual([row["record_id"] for row in own], [visit["id"]])
        self.assertEqual(self.write("post", "logout/", {}).status_code, 200)
        self.assertEqual(self.client.get(API + "dashboard/").status_code, 401)
        colleague = account("fixture-a-colleague", Profile.Role.VETERINARIAN, clinic=self.clinic_a)
        self.client.force_login(colleague)
        self.assertEqual(self.get_data("dashboard/")["recent_records"], [])
        edited = self.write("patch", f"visits/{visit['id']}/", {"notes": "Fictional teammate note"})
        self.assertEqual(edited.status_code, 200, edited.content)
        self.assertEqual([row["record_id"] for row in self.get_data("dashboard/")["recent_records"]], [visit["id"]])
        self.client.force_login(self.provider_a)
        creator_activity = self.get_data("dashboard/")["recent_records"][0]
        self.assertEqual(creator_activity["record_id"], visit["id"])
        self.assertEqual(parse_datetime(creator_activity["last_record_at"]), Visit.objects.get(pk=visit["id"]).created_at)

        Profile.objects.filter(user=self.provider_a).update(clinic=self.clinic_b)
        self.client.force_login(self.provider_a)
        self.assertEqual(self.get_data("dashboard/")["recent_records"], [])
```

</details>

#### T11

`apps.vert_core.tests_metamorphic.RecordMetamorphicTests.test_mr4_teammate_activity_leaves_personal_recents_unchanged`

[Executed test script in MR4](#mr4--personal-activity-attribution)

#### T12

`apps.vert_core.tests_final_records.FinalRecordRegressionTests.test_dashboard_counts_distinct_recent_clinic_patients_and_reacts_to_status_changes`

<details>
<summary>Show test script</summary>

[apps/vert_core/tests_final_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/tests_final_records.py)

```python
    def test_dashboard_counts_distinct_recent_clinic_patients_and_reacts_to_status_changes(self):
        self.client.force_login(self.provider_b)
        self.create_visit(self.pet_b, status="completed", occurred_at=self.now.isoformat())
        self.client.force_login(self.provider_a)
        initial = self.get_data("dashboard/")
        self.assertEqual(initial["recent_record_count"], 2)
        self.assertEqual(initial["recent_records"], [])
        past = self.now - timedelta(days=31)
        Pet.objects.filter(clinic=self.clinic_a).update(created_at=past, updated_at=past)
        self.assertEqual(self.get_data("dashboard/")["recent_record_count"], 0)
        future = self.create_visit(self.pet_a)
        scheduled = self.get_data("dashboard/")
        self.assertEqual(scheduled["recent_record_count"], 1)
        self.assertEqual([record["record_id"] for record in scheduled["recent_records"]], [future["id"]])

        self.create_visit(self.pet_a, status="completed", occurred_at=self.now.isoformat())
        dashboard = self.get_data("dashboard/")
        self.assertEqual(dashboard["recent_record_count"], 1)
        self.assertEqual(dashboard["upcoming_visit_count"], 1)
        cancelled = self.write("patch", f"visits/{future['id']}/", {"status": "cancelled"})
        self.assertEqual(cancelled.status_code, 200, cancelled.content)
        after = self.get_data("dashboard/")
        self.assertEqual(after["upcoming_visit_count"], 0)
        self.assertEqual(after["upcoming_visits"], [])
        self.assertEqual(after["recent_record_count"], 1)
        self.assertEqual([record["record_id"] for record in after["recent_records"]], [future["id"]])
```

</details>

#### T13

`apps.vert_core.tests_metamorphic.RecordMetamorphicTests.test_mr7_eligible_local_visit_adds_one_to_upcoming_count`

[Executed test script in MR7](#mr7--upcoming-visit-count-and-rows)

#### T14

`apps.vert_core.tests_final_records.FinalRecordRegressionTests.test_reproductive_status_validates_create_and_edit_and_preserves_history`

<details>
<summary>Show test script</summary>

[apps/vert_core/tests_final_records.py](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/apps/vert_core/tests_final_records.py)

```python
    def test_reproductive_status_validates_create_and_edit_and_preserves_history(self):
        self.client.force_login(self.provider_a)
        path = f"pets/{self.pet_a.pk}/"
        pet_fields = {"owner_id": self.owner_a.pk, "name": "Fictional Finch", "species": "dog"}
        for fields in (
            {"sex": "male", "reproductive_status": "spayed"},
            {"sex": "female", "reproductive_status": "neutered"},
            {"sex": "unknown", "reproductive_status": "spayed"},
            {"reproductive_status": "neutered"},
        ):
            with self.subTest(fields=fields):
                invalid = self.write("post", "pets/", {**pet_fields, **fields})
                self.assertEqual(invalid.status_code, 400, invalid.content)
                self.assertEqual(set(invalid.json()["errors"]), {"reproductive_status"})
        self.assertFalse(Pet.objects.filter(name=pet_fields["name"]).exists())

        male = self.write("patch", path, {"sex": "male", "reproductive_status": "neutered"})
        self.assertEqual(male.status_code, 200, male.content)
        invalid_edit = self.write("patch", path, {"sex": "female"})
        self.assertEqual(invalid_edit.status_code, 400, invalid_edit.content)
        self.assertEqual(set(invalid_edit.json()["errors"]), {"reproductive_status"})
        self.assertEqual(self.get_data(path)["reproductive_status"], "neutered")
        female = self.write("patch", path, {"sex": "female", "reproductive_status": "spayed"})
        self.assertEqual(female.status_code, 200, female.content)
        self.assertEqual(self.get_data(path)["reproductive_status_label"], "Spayed")
        for status in ("intact", "unknown"):
            with self.subTest(status=status):
                edited = self.write("patch", path, {"sex": "unknown", "reproductive_status": status})
                self.assertEqual(edited.status_code, 200, edited.content)
                self.assertEqual(self.get_data(path)["reproductive_status"], status)

        Pet.objects.filter(pk=self.pet_a2.pk).update(sex="female", reproductive_status="neutered")
        old_path = f"pets/{self.pet_a2.pk}/"
        old_edit = self.write("patch", old_path, {"notes": "Fictional historical note"})
        self.assertEqual(old_edit.status_code, 200, old_edit.content)
        self.assertEqual(self.get_data(old_path)["reproductive_status"], "neutered")
```

</details>

#### T15

`RecordForm.test.jsx > record relationships and historical values MR2 preserves pet matches for an equivalent query`

[Executed test script in MR2](#mr2--whitespace-tolerant-pet-search)

#### T16

`RecordForm.test.jsx > record relationships and historical values MR1 preserves pet matches for an equivalent query`

[Executed test script in MR1](#mr1--case-insensitive-pet-search)

#### T17

`RecordForm.test.jsx > record relationships and historical values saves only a selected pet and a vet from the assigned clinic, which is read-only`

<details>
<summary>Show test script</summary>

[frontend/src/test/RecordForm.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/RecordForm.test.jsx)

```jsx
  it('saves only a selected pet and a vet from the assigned clinic, which is read-only', async () => {
    const user = userEvent.setup();
    const saveVisit = vi.fn().mockResolvedValue({ id: 42 });
    setup({
      options: async () => visitOptions,
      saveVisit,
    }, { kind: 'visit' });

    const pet = await screen.findByRole('combobox', { name: 'Pet' });
    const clinic = screen.getByRole('textbox', { name: 'Clinic' });
    const clinician = screen.getByRole('combobox', { name: /^Clinician/ });
    expect(clinic).toHaveValue('Test clinic');
    expect(clinic).toHaveAttribute('readonly');
    await waitFor(() => expect(clinician).toHaveValue('5'));
    const vets = within(clinician).getAllByRole('option').map((option) => option.textContent);
    expect(vets).toContain('Second vet');
    expect(vets).not.toContain('Other clinic vet');
    await user.selectOptions(clinician, '6');
    await user.type(pet, '101');
    await user.click(await screen.findByRole('option', { name: /Pepper/ }));
    await user.clear(pet);
    await user.type(pet, 'Unlisted patient');
    expect(await screen.findByText('No pets found')).toBeVisible();
    await user.type(screen.getByLabelText(/^Visit reason/), 'Routine examination');
    await user.type(screen.getByLabelText(/^Visit date and time/), '2026-12-02T10:00');
    await user.selectOptions(screen.getByLabelText(/^Visit status/), 'completed');
    const save = screen.getByRole('button', { name: 'Save record' });
    await user.click(save);
    expect(saveVisit).not.toHaveBeenCalled();

    await user.clear(pet);
    await user.type(pet, 'FICT0002');
    await user.click(await screen.findByRole('option', { name: /Fern/ }));
    await user.click(save);

    expect(await screen.findByText('Saved visit detail')).toBeInTheDocument();
    expect(saveVisit).toHaveBeenCalledWith(expect.objectContaining({ pet_id: '12' }), undefined);
    expect(saveVisit.mock.calls[0][0]).not.toHaveProperty('clinic_id');
    expect(saveVisit.mock.calls[0][0].clinician_id).toBe('6');
  });
```

</details>

#### T18

`RecordForm.test.jsx > record relationships and historical values MR5 swaps sex-specific status choices and keeps shared choices`

[Executed test script in MR5](#mr5--sex-dependent-reproductive-status)

#### T19

`App.test.jsx > provider navigation and integration states preserves registration fields on a validation error and confirms a retried request`

<details>
<summary>Show test script</summary>

[frontend/src/test/App.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/App.test.jsx)

```jsx
  it('preserves registration fields on a validation error and confirms a retried request', async () => {
    const user = userEvent.setup();
    const error = Object.assign(new Error('Check the highlighted fields.'), {
      errors: { clinic_id: ['Enter the clinic name or identifier.'] },
    });
    const register = vi.spyOn(authApi, 'register')
      .mockRejectedValueOnce(error)
      .mockResolvedValueOnce({
        confirmed: true,
        status: 'pending',
        message: 'Your request will be reviewed before clinic access is granted.',
      });
    renderApp('/register', { user: null });
    const values = {
      'Full name': 'Jamie Smith',
      Email: 'jamie@example.test',
      'Clinic name or identifier': 'Test clinic',
      Password: 'Sample-value-2026!',
      'Confirm password': 'Sample-value-2026!',
    };
    for (const [label, value] of Object.entries(values)) {
      await user.type(screen.getByLabelText(new RegExp(`^${label}`), { selector: 'input' }), value);
    }
    await user.click(screen.getByRole('button', { name: 'Register' }));
    expect(await screen.findByText('Enter the clinic name or identifier.')).toBeInTheDocument();
    expect(screen.getByLabelText(/^Full name/)).toHaveValue(values['Full name']);
    const clinic = screen.getByLabelText(/^Clinic name or identifier/);
    await user.clear(clinic);
    await user.type(clinic, 'Test Veterinary Clinic');
    await user.click(screen.getByRole('button', { name: 'Register' }));
    expect(await screen.findByText(/request will be reviewed/)).toBeInTheDocument();
    expect(register).toHaveBeenLastCalledWith({
      name: values['Full name'], email: values.Email, clinic_id: 'Test Veterinary Clinic',
      password: values.Password, confirm_password: values['Confirm password'],
    });
    expect(screen.getByRole('link', { name: 'Sign in' })).toBeVisible();
    expect(screen.queryByRole('heading', { name: 'Dashboard' })).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Password', { exact: false })).not.toBeInTheDocument();
  });
```

</details>

#### T20

`App.test.jsx > provider navigation and integration states replaces a stale connection error when the login service becomes reachable`

<details>
<summary>Show test script</summary>

[frontend/src/test/App.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/App.test.jsx)

```jsx
  it('replaces a stale connection error when the login service becomes reachable', async () => {
    const user = userEvent.setup();
    vi.spyOn(authApi, 'session')
      .mockRejectedValueOnce(new Error('Cannot reach Django.'))
      .mockResolvedValueOnce({ user: null });
    vi.spyOn(authApi, 'login').mockRejectedValue(new Error('Sign-in failed. Check your account details.'));
    render(
      <MemoryRouter initialEntries={['/login']}>
        <AuthProvider><App /></AuthProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText('Cannot reach Django.')).toBeInTheDocument();
    await user.type(screen.getByLabelText(/^Username/), 'example');
    await user.type(screen.getByLabelText(/^Password/), 'sample-password');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText(/sign-in failed/i)).toBeInTheDocument();
    expect(screen.queryByText('Cannot reach Django.')).not.toBeInTheDocument();
  });
```

</details>

#### T21

`App.test.jsx > provider navigation and integration states validates login, handles auth failures, and never stores credentials`

<details>
<summary>Show test script</summary>

[frontend/src/test/App.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/App.test.jsx)

```jsx
  it('validates login, handles auth failures, and never stores credentials', async () => {
    const user = userEvent.setup();
    const auth = renderApp('/login', {
      user: null,
      login: vi.fn().mockRejectedValue(new Error('Invalid credentials')),
    });
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(auth.login).not.toHaveBeenCalled();
    await user.type(screen.getByLabelText(/Username/), 'provider');
    await user.type(screen.getByLabelText(/Password/), 'wrong');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText('Invalid credentials')).toBeInTheDocument();
    expect(localStorage.length).toBe(0);
  });
```

</details>

#### T22

`FrontendUpdates.test.jsx > pet owner dashboard lets the owner edit their own contact details, without the clinic's notes`

<details>
<summary>Show test script</summary>

[frontend/src/test/FrontendUpdates.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/FrontendUpdates.test.jsx)

```jsx
  it('lets the owner edit their own contact details, without the clinic\'s notes', async () => {
    const user = userEvent.setup();
    recordsApi.owner.mockResolvedValue({ ...ownRecord, notes: 'Clinic note.' });
    vi.spyOn(recordsApi, 'options').mockResolvedValue({});
    const save = vi.spyOn(recordsApi, 'saveOwner').mockResolvedValue({ id: 44 });
    render(<TestApp path="/owners/44" user={owner} permissions={ownerPermissions} />);
    await user.click(await screen.findByRole('link', { name: 'Edit my details' }));
    expect(await screen.findByRole('heading', { name: 'Edit my account', level: 1 })).toBeInTheDocument();
    await screen.findByDisplayValue('1 Fictional Way');
    expect(screen.queryByRole('textbox', { name: /Owner notes/ })).not.toBeInTheDocument();
    const address = screen.getByRole('textbox', { name: /Address/ });
    await user.clear(address);
    await user.type(address, '2 Fictional Way');
    await user.click(screen.getByRole('button', { name: 'Save record' }));
    await waitFor(() => expect(save).toHaveBeenCalled());
    expect(save.mock.calls[0][0]).toMatchObject({ address: '2 Fictional Way' });
    expect(save.mock.calls[0][0]).not.toHaveProperty('notes');
  });
```

</details>

#### T23

`RecordForm.test.jsx > medication name selection keeps the saved name and classification on edit without calling the catalog`

<details>
<summary>Show test script</summary>

[frontend/src/test/RecordForm.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/RecordForm.test.jsx)

```jsx
  it('keeps the saved name and classification on edit without calling the catalog', async () => {
    const user = userEvent.setup();
    const saveMedication = vi.fn().mockResolvedValue({ id: 42 });
    const offlineCatalog = vi.fn().mockRejectedValue(new Error('Catalog unavailable.'));
    const storedRecord = {
      pet_id: 101,
      visit_id: null,
      name: 'Existing prescription',
      directions: 'Existing directions',
      status: 'active',
      clinical_attention: 'ADDITIONAL_REVIEW',
      updated_at: '2026-12-02T15:03:33.024139+00:00',
      permissions: { update: true },
    };
    setup(
      { options, searchMedications: offlineCatalog, medication: async () => storedRecord, saveMedication },
      { kind: 'medication', id: 42 },
    );
    await screen.findByDisplayValue(storedRecord.name);
    expect(screen.getByRole('img', { name: /additional review/i })).toBeInTheDocument();

    await user.type(screen.getByRole('textbox', { name: 'Dosage / directions' }), ' revised');
    await user.click(screen.getByRole('button', { name: 'Save record' }));
    expect(await screen.findByText('Saved medication detail')).toBeInTheDocument();
    expect(saveMedication).toHaveBeenCalledWith(
      expect.objectContaining({
        name: storedRecord.name,
        directions: 'Existing directions revised',
        updated_at: storedRecord.updated_at,
      }),
      '42',
    );
    expect(saveMedication.mock.calls[0][0]).not.toHaveProperty('clinical_attention');
    expect(offlineCatalog).not.toHaveBeenCalled();
  });
```

</details>

#### T24

`RecordForm.test.jsx > medication name selection passes the signed FDA selection with the name and visit to the save service`

<details>
<summary>Show test script</summary>

[frontend/src/test/RecordForm.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/RecordForm.test.jsx)

```jsx
  it('passes the signed FDA selection with the name and visit to the save service', async () => {
    const user = userEvent.setup();
    const saveMedication = vi.fn().mockResolvedValue({ id: 42 });
    setup({ options, saveMedication, searchMedications }, { kind: 'medication' });
    await fillMedicationDetails(user);

    const name = screen.getByRole('combobox', { name: 'Medication name' });
    await user.type(name, 'SAMPLE ING');
    const matches = await within(screen.getByRole('listbox')).findAllByRole('option');
    expect(matches.map((option) => option.textContent)).toEqual(['Sample veterinary product']);
    await user.keyboard('{Enter}');
    expect(name).toHaveValue('Sample veterinary product');
    expect(screen.getByRole('img', { name: /not reviewed/i })).toBeInTheDocument();
    await user.clear(name);
    await user.type(name, 'Other');
    expect(await screen.findByRole('option', { name: 'Other veterinary product' })).toBeInTheDocument();
    await user.keyboard('{Escape}');
    expect(name).toHaveValue('Sample veterinary product');
    await user.click(screen.getByRole('button', { name: 'Save record' }));

    expect(await screen.findByText('Saved medication detail')).toBeInTheDocument();
    expect(saveMedication).toHaveBeenCalledWith(
      expect.objectContaining({
        pet_id: '101',
        visit_id: '201',
        name: 'Sample veterinary product',
        catalog_id: 'signed-catalog-selection',
        directions: 'Fictional test directions',
        status: 'active',
      }),
      undefined,
    );
    expect(saveMedication.mock.calls[0][0]).not.toHaveProperty('clinical_attention');
  });
```

</details>

#### T25

`RecordForm.test.jsx > medication name selection saves a manually entered name during a catalog outage`

<details>
<summary>Show test script</summary>

[frontend/src/test/RecordForm.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/RecordForm.test.jsx)

```jsx
  it('saves a manually entered name during a catalog outage', async () => {
    const user = userEvent.setup();
    const saveMedication = vi.fn().mockResolvedValue({ id: 42 });
    const search = vi.fn((query) => query === 'Sample'
      ? searchMedications(query)
      : Promise.reject(new Error('Catalog unavailable.')));
    setup({ options, saveMedication, searchMedications: search }, { kind: 'medication' });
    await fillMedicationDetails(user);

    const name = screen.getByRole('combobox', { name: 'Medication name' });
    await user.type(name, 'Sample');
    await user.click(await screen.findByRole('option', { name: 'Sample veterinary product' }));
    await user.clear(name);
    await user.type(name, 'Unlisted product');
    expect(await screen.findByText(/catalog unavailable/i)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Save record' }));

    expect(await screen.findByText('Saved medication detail')).toBeInTheDocument();
    expect(saveMedication).toHaveBeenCalledWith(
      expect.objectContaining({ name: 'Unlisted product' }),
      undefined,
    );
    expect(saveMedication.mock.calls[0][0]).not.toHaveProperty('catalog_id');
  });
```

</details>

#### T26

`RecordForm.test.jsx > record relationships and historical values preserves an unknown adoption value when editing other pet fields`

<details>
<summary>Show test script</summary>

[frontend/src/test/RecordForm.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/RecordForm.test.jsx)

```jsx
  it('preserves an unknown adoption value when editing other pet fields', async () => {
    const user = userEvent.setup();
    const savePet = vi.fn().mockResolvedValue({ id: 42 });
    const storedPet = {
      id: 42,
      name: 'Sample dog',
      species: 'dog',
      owner_id: 101,
      adopted: null,
      permissions: { update: true },
    };
    setup({
      options: async () => ({
        owners: [{ id: 101, first_name: 'Jamie', last_name: 'Smith' }],
        species: [{ value: 'dog', label: 'Dog' }],
      }),
      pet: async () => storedPet,
      savePet,
    }, { kind: 'pet', id: 42 });

    await screen.findByDisplayValue(storedPet.name);
    await user.type(screen.getByRole('textbox', { name: 'Medical notes' }), 'Fictional notes');
    await user.click(screen.getByRole('button', { name: 'Save record' }));
    expect(await screen.findByText('Saved pet detail')).toBeInTheDocument();
    expect(savePet).toHaveBeenCalledWith(
      expect.objectContaining({ adopted: null, notes: 'Fictional notes' }),
      '42',
    );
  });
```

</details>

#### T27

`RecordForm.test.jsx > record relationships and historical values requires a clinic when a global administrator can choose multiple clinics`

<details>
<summary>Show test script</summary>

[frontend/src/test/RecordForm.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/RecordForm.test.jsx)

```jsx
  it('requires a clinic when a global administrator can choose multiple clinics', async () => {
    const user = userEvent.setup();
    const saveOwner = vi.fn().mockResolvedValue({ id: 42 });
    setup({
      options: async () => ({ clinics: [{ id: 1, name: 'First clinic' }, { id: 2, name: 'Second clinic' }] }),
      saveOwner,
    }, { permissions: { owners_create: true, clinics_edit: true } });

    const clinic = await screen.findByRole('combobox', { name: 'Clinic' });
    await user.type(screen.getByLabelText(/First name/), 'Jamie');
    await user.type(screen.getByLabelText(/Last name/), 'Smith');
    const saveButton = screen.getByRole('button', { name: 'Save record' });
    await user.click(saveButton);
    expect(await screen.findByText('Choose the clinic responsible for this owner.')).toBeInTheDocument();
    expect(saveOwner).not.toHaveBeenCalled();

    await user.selectOptions(clinic, '2');
    await user.click(saveButton);
    expect(await screen.findByText('Saved owner detail')).toBeInTheDocument();
    expect(saveOwner).toHaveBeenCalledWith(expect.objectContaining({ clinic_id: '2' }), undefined);
  });
```

</details>

#### T28

`RecordForm.test.jsx > record relationships and historical values saves the pet first, then uploads a chosen photo for it`

<details>
<summary>Show test script</summary>

[frontend/src/test/RecordForm.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/RecordForm.test.jsx)

```jsx
  it('saves the pet first, then uploads a chosen photo for it', async () => {
    const user = userEvent.setup();
    const calls = [];
    const savePet = vi.fn().mockImplementation(async () => { calls.push('save'); return { id: 42 }; });
    const uploadPetPhoto = vi.fn().mockImplementation(async () => { calls.push('photo'); return { id: 42 }; });
    setup({
      options: async () => ({ owners: [{ id: 101, first_name: 'Jamie', last_name: 'Smith' }] }),
      pet: async () => ({ id: 42, name: 'Sample dog', species: 'dog', owner_id: 101, permissions: { update: true } }),
      savePet,
      uploadPetPhoto,
    }, { kind: 'pet', id: 42 });

    await screen.findByDisplayValue('Sample dog');
    const file = new File(['fictional'], 'dog.jpg', { type: 'image/jpeg' });
    await user.upload(screen.getByLabelText(/Pet photograph/), file);
    await user.click(screen.getByRole('button', { name: 'Save record' }));
    expect(await screen.findByText('Saved pet detail')).toBeInTheDocument();
    expect(savePet.mock.calls[0][0]).not.toHaveProperty('photo');
    expect(uploadPetPhoto).toHaveBeenCalledWith(42, file);
    expect(calls).toEqual(['save', 'photo']);
  });
```

</details>

#### T29

`RecordForm.test.jsx > record save confirmation navigates only after an actual saved-record response from the service`

<details>
<summary>Show test script</summary>

[frontend/src/test/RecordForm.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/RecordForm.test.jsx)

```jsx
  it('navigates only after an actual saved-record response from the service', async () => {
    const user = userEvent.setup();
    const saveOwner = vi.fn().mockResolvedValue({ id: 42 });
    setup({ saveOwner });
    await user.type(screen.getByLabelText(/First name/), 'Jamie');
    await user.type(screen.getByLabelText(/Last name/), 'Smith');
    await user.click(screen.getByRole('button', { name: 'Save record' }));
    expect(await screen.findByText('Saved owner detail')).toBeInTheDocument();
    expect(saveOwner).toHaveBeenCalledWith(
      expect.objectContaining({ first_name: 'Jamie', last_name: 'Smith', email: null }),
      undefined,
    );
  });
```

</details>

#### T30

`RecordForm.test.jsx > record save confirmation opens edit fields only after a delayed record has populated the draft`

<details>
<summary>Show test script</summary>

[frontend/src/test/RecordForm.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/RecordForm.test.jsx)

```jsx
  it('opens edit fields only after a delayed record has populated the draft', async () => {
    const user = userEvent.setup();
    let finishLoad;
    const pendingOwner = new Promise((resolve) => { finishLoad = resolve; });
    const saveOwner = vi.fn().mockResolvedValue({ id: 42 });
    setup({ owner: () => pendingOwner, saveOwner }, { id: 42 });

    expect(screen.queryByLabelText(/^Emergency contact name/)).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Save record' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Check form' })).toBeDisabled();
    expect(saveOwner).not.toHaveBeenCalled();

    const version = '2026-12-03T15:00:00.123456Z';
    await act(async () => finishLoad({
      id: 42, first_name: 'Jamie', last_name: 'Smith', emergency_contact_name: 'Original contact',
      permissions: { update: true }, updated_at: version,
    }));
    const contact = await screen.findByLabelText(/^Emergency contact name/);
    expect(contact).toHaveValue('Original contact');
    await user.clear(contact);
    await user.type(contact, 'New contact');
    await user.click(screen.getByRole('button', { name: 'Save record' }));

    expect(await screen.findByText('Saved owner detail')).toBeInTheDocument();
    expect(saveOwner).toHaveBeenCalledWith(expect.objectContaining({
      first_name: 'Jamie', emergency_contact_name: 'New contact', updated_at: version,
    }), '42');
  });
```

</details>

#### T31

`RecordForm.test.jsx > record save confirmation preserves input on a server field error and does not navigate`

<details>
<summary>Show test script</summary>

[frontend/src/test/RecordForm.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/RecordForm.test.jsx)

```jsx
  it('preserves input on a server field error and does not navigate', async () => {
    const user = userEvent.setup();
    const error = new Error('Validation failed');
    error.errors = { email: ['Email could not be accepted.'] };
    setup({ saveOwner: vi.fn().mockRejectedValue(error) });
    await user.type(screen.getByLabelText(/First name/), 'Jamie');
    await user.type(screen.getByLabelText(/Last name/), 'Smith');
    await user.click(screen.getByRole('button', { name: 'Save record' }));
    expect(
      await screen.findByText('Email could not be accepted.'),
    ).toBeInTheDocument();
    expect(screen.getByLabelText(/First name/)).toHaveValue('Jamie');
    expect(screen.queryByText('Saved owner detail')).not.toBeInTheDocument();
  });
```

</details>

#### T32

`RecordForm.test.jsx > record save confirmation rejects an unconfirmed response`

<details>
<summary>Show test script</summary>

[frontend/src/test/RecordForm.test.jsx](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/RecordForm.test.jsx)

```jsx
  it('rejects an unconfirmed response', async () => {
    const user = userEvent.setup();
    setup({ saveOwner: vi.fn().mockResolvedValue({}) });
    await user.type(screen.getByLabelText(/First name/), 'Jamie');
    await user.type(screen.getByLabelText(/Last name/), 'Smith');
    await user.click(screen.getByRole('button', { name: 'Save record' }));
    expect(
      await screen.findByText(/No save was confirmed/),
    ).toBeInTheDocument();
  });
```

</details>

#### T33

`validation.test.js > record input integrity checks confirmation without trimming passwords`

<details>
<summary>Show test script</summary>

[frontend/src/test/validation.test.js](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/validation.test.js)

```javascript
  it('checks confirmation without trimming passwords', () => {
    expect(
      validate(formDefinitions.registration.fields, {
        password: 'abc ',
        confirm_password: 'abc',
      }).confirm_password,
    ).toBe('Passwords must match.');
  });
```

</details>

#### T34

`validation.test.js > record input integrity requires identity and validates email without changing input`

<details>
<summary>Show test script</summary>

[frontend/src/test/validation.test.js](https://github.com/acutler2929/veterinary_emergency_records_transfer/blob/012d1502ee5444e4f1b435c3f12d4313c3e1b149/frontend/src/test/validation.test.js)

```javascript
  it('requires identity and validates email without changing input', () => {
    const values = { first_name: '  ', last_name: '', email: 'invalid', phone: '555-0100' };
    expect(validate(formDefinitions.owner.fields, values)).toMatchObject({
      first_name: 'First name is required.',
      last_name: 'Last name is required.',
      email: 'Enter a valid email address.',
    });
    expect(values.phone).toBe('555-0100');
  });
```

</details>

#### T35

`Phone.test.jsx > telephone formatting formats or preserves +39 02 123456 as +39 02 123456`

<details>
<summary>Show test script</summary>

[frontend/src/test/Phone.test.jsx](../frontend/src/test/Phone.test.jsx)

```jsx
  it.each([
    ['+12695550100', '+1 (269) 555-0100'],
    ['12695550100', '1 (269) 555-0100'],
    ['+1', '+1'],
    ['+39 02 123456', '+39 02 123456'],
    ['+44 20 7946 0958', '+44 20 7946 0958'],
    ['26955501009', '26955501009'],
    ['2695550100x', '2695550100x'],
    ['2695550100 ext 2', '2695550100 ext 2'],
  ])('formats or preserves %s as %s', (input, expected) => {
    expect(formatPhone(input)).toBe(expected);
  });
```

</details>

#### T36

`Phone.test.jsx > telephone formatting formats or preserves 26955501009 as 26955501009`

[Test script and parameter table under T35](#t35)

#### T37

`Phone.test.jsx > telephone formatting moves the caret past generated punctuation on Backspace and can clear the whole number`

<details>
<summary>Show test script</summary>

[frontend/src/test/Phone.test.jsx](../frontend/src/test/Phone.test.jsx)

```jsx
  it('moves the caret past generated punctuation on Backspace and can clear the whole number', async () => {
    const user = userEvent.setup();
    render(<PhoneInput initialValue="2695550100" />);
    const phone = screen.getByRole('textbox');
    await user.click(phone);
    phone.setSelectionRange(6, 6);
    await user.keyboard('{Backspace}');
    expect(phone).toHaveValue('(269) 555-0100');
    expect(phone.selectionStart).toBe(4);
    await user.keyboard('{Backspace}');
    expect(phone).toHaveValue('(265) 550-100');
    expect(phone.selectionStart).toBe(3);
    await user.keyboard('{End}{Backspace>9/}');
    expect(phone).toHaveValue('');
  });
```

</details>

#### T38

`apps.vert_core.tests_phone.PhoneRecordTests.test_invalid_phone_values_leave_saved_record_intact`

<details>
<summary>Show test script</summary>

[apps/vert_core/tests_phone.py](../apps/vert_core/tests_phone.py)

```python
    def test_invalid_phone_values_leave_saved_record_intact(self):
        self.client.force_login(self.provider)
        owner = Owner.objects.create(
            clinic=self.clinic, first_name="Fictional", last_name="Caller", phone="+12695550100",
        )
        for field, value in [
            ("phone", "26955501009"), ("phone", "0695550100"), ("phone", "+1 (069) 555-0100"),
            ("phone", "2695550100x"),
            ("phone", "2695550100 ext 2"), ("emergency_contact_phone", "+4420"),
            ("emergency_contact_phone", "+0123456789"), ("emergency_contact_phone", "+4420794609581234"),
        ]:
            with self.subTest(field=field, value=value):
                result = self.write("patch", f"owners/{owner.pk}/", {field: value})
                self.assertEqual(result.status_code, 400, result.content)
                self.assertEqual(set(result.json()["errors"]), {field})
                owner.refresh_from_db()
                self.assertEqual(owner.phone, "+12695550100")
                self.assertEqual(owner.emergency_contact_phone, "")
```

</details>

#### T39

`Phone.test.jsx > telephone formatting MR10 typing then backspacing one digit restores the value across separator boundaries`

[Executed test script in MR10](#mr10--telephone-separator-boundaries)
