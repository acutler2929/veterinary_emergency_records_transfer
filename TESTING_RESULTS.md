# VERT Final Testing Report

## 1. Testing Overview

| Item | Evidence |
| --- | --- |
| Project and submission | Veterinary Emergency Records Transfer (VERT), CS 4910 Fall 2026 |
| Testing date | December 4, 2026 (America/New_York) |
| Git | Local `JakesTest`, base commit `55f1e9e`, with the uncommitted implementation, tests, and report in this working tree |
| Environment | Windows and PowerShell, Python 3.11.5, Django 5.2.20, Node 24.22.1, pnpm 11.28.7, React 19, Vite 8, Vitest 5, Playwright 1.64, Chrome 158, Docker Desktop 29.10.1, PostgreSQL 17.12, and in-memory SQLite 3.42.0 |
| Data | Fictional accounts and patients in Django's test databases and a separate local Compose stack |

The scope covered sex-aware reproductive status, clinic dashboard counts, personal recent activity, searchable visit-patient selection, authenticated visit assignments, clinic-scoped visit management, persistence, and existing frontend/API workflows.

The phone follow-up fetched `origin/gage-dev` and compared it with `JakesTest`. The merge base was `e7619f9`, with 19 commits unique to `JakesTest` and one incoming commit, `91f3073`. That commit introduced `formatPhone` and connected it to the shared telephone field. The local integration retains both changes and adapts them for prefix preservation, validation, and cursor movement while keeping the existing uncommitted VERT work.

## 2. Baseline and Regression Testing

### Initial VERT run

| Command or suite | Observed result |
| --- | --- |
| `pnpm --dir frontend test --maxWorkers 2 --testTimeout 15000` | 105 passed across 6 files, 0 failed. Covered React components, form validation, and API requests. |
| `pnpm --dir frontend test --maxWorkers 1 --testTimeout 15000` | Final working-tree run passed all 105 cases across 6 files. |
| `pnpm --dir frontend lint` and `pnpm --dir frontend build` | Both passed. The Vite build produced the production HTML, CSS, and JavaScript. |
| `python manage.py test --settings=vert.frontend_test_settings --noinput --verbosity 2` | 64 passed, 0 failed on in-memory SQLite. Included the scoped API and historical migration fixtures. The final run with `--verbosity 1` also passed all 64. |
| `python manage.py test --settings=vert.settings_owner --noinput --verbosity 1` | 64 passed, 0 failed on isolated PostgreSQL through Django's temporary test database. |
| `python manage.py check --settings=vert.frontend_test_settings`, `python manage.py check`, `python manage.py makemigrations --check --dry-run --settings=vert.frontend_test_settings`, and `python manage.py migrate --check --settings=vert.settings_owner` | Both system checks clean, zero migration drift, and no pending migrations on the isolated PostgreSQL stack. |
| Chrome Playwright `provider.spec.js` | 11 passed, 0 failed using route fixtures. Included mobile, preview, authentication and medication search. |
| Chrome Playwright `compose.spec.js` | 4 initial workflows passed, 0 failed, including a live openFDA lookup. The cross-clinic browser search rerun and persisted-record check both passed after rebuilding and restarting the stack. |
| Chrome Playwright `live.spec.js` | 1 passed, 0 failed on React, Django, and isolated PostgreSQL, including a repeat against the final production build. The medication provider response was deterministic. |
| `python manage.py shell --settings=vert.frontend_test_settings -c <fixture smoke>` | Seeded four demo and 148 preview pets in migrated memory-only SQLite. Two new demo pets were female and Spayed. Reseeding preserved a historical female/Neutered value. |
| `git diff --check` | Passed. Git printed Windows line-ending conversion notices. |

The isolated Compose project started on port 18087. Its database was exposed on loopback 15447 for the Windows Django PostgreSQL checks. The deterministic fixture server used port 18082. The development stack was outside the verification scope.

Parallel frontend attempts encountered intermittent Windows file locks in `node_modules` in the OneDrive checkout. An outdated owner edit fixture also failed on the first attempt. The fixture now supplies clinic options and waits for edit fields. The complete six-file suite and its restored mutation baseline passed.

### Phone integration rerun

| Command or verification | Observed result |
| --- | --- |
| `pnpm --dir frontend test Phone.test.jsx --maxWorkers 1 --testTimeout 15000` | 13 passed. Covered national and `+1` formatting, international input, invalid input retention, cursor movement, and owner and clinic fields. |
| `python manage.py test apps.vert_core.tests_phone --settings=vert.frontend_test_settings --noinput --verbosity 2` | 3 passed. Verified canonical persistence, clinic phone clearing, and field-level rejection without changing stored values. |
| `python manage.py test --settings=vert.frontend_test_settings --noinput --verbosity 1` | 67 passed from the working tree on in-memory SQLite. |
| Complete local suites, with passing mutation baselines and restored runs | 118 Vitest and 67 Django cases per run. |
| `docker compose -p vertphoneqa run --rm migrate python manage.py test --settings=vert.settings_owner --noinput --verbosity 1` | 67 passed on isolated PostgreSQL. |
| `pnpm --dir frontend test:e2e provider.spec.js compose.spec.js --grep-invert 'after a Compose restart' --output ../.backend-test/phone-browser-results` | 16 passed in Chrome, including the newly added phone workflow. The oversized entry returned HTTP 400 and remained visible. The valid US and international values survived a reload and edit. |
| `pnpm --dir frontend lint` and `docker compose -p vertphoneqa up --build -d` | Passed, including the production frontend build. |
| `manage.py check`, `makemigrations --check --dry-run`, and `migrate --check` | System check clean, no model drift, and no pending migrations on isolated PostgreSQL. |

The first Windows Vitest attempt stopped after a 105-case baseline. A second attempt established a passing baseline, then returned incomplete executions for two mutants and was stopped. A direct Windows run also reported EBUSY while opening a jsdom dependency in the OneDrive checkout. The complete 118-case Linux baseline and the Linux mutation rerun are the frontend results used here. The 25 non-overlapping files from the previous VERT work are byte-for-byte identical. The shared field, browser test file, mutation runner, and this report were extended.

### Submission verification

| Final run on December 4, 2026 | Result |
| --- | --- |
| Vitest in the Linux frontend image | 118 passed across 7 files |
| Django with in-memory SQLite | 67 passed |
| Django with isolated PostgreSQL in the `vertsubmitqa` project | 67 passed |
| Chrome Playwright against the isolated Compose stack | 16 provider and Compose cases passed, plus 1 persistence case after restarting the web service |
| ESLint, production frontend build, Django system check, and migration checks | Passed |

The final suites exercised the documented metamorphic relations. Sections 4 and 5 retain the completed mutation run, including its matching restored-source checks. All browser and database test writes used fictional records in the isolated project.

## 3. Metamorphic Testing

### React forms

The following cases render the production form and interact through its accessible controls. The two search transformations hold the authorized option set fixed.

| ID and unit | Source case | Follow-up case | Expected relationship | Observed result |
| --- | --- | --- | --- | --- |
| MR1 · Visit Pet combobox | Type `pepper` | Type `pEpPeR` | Same matching option list | **Pass.** Both queries returned the same single Pepper option. |
| MR2 · Visit Pet combobox | Type `pepper` | Type `  pepper  ` | Same matching option list | **Pass.** The padded query returned the same single Pepper option. |
| MR5 · Pet form | Select Male, then Neutered | Change sex to Female, then change to Unknown after choosing Intact | Spayed replaces Neutered, Intact and Unknown remain available, an incompatible selection clears, and a shared selection survives | **Pass.** The shared choices stayed available, Neutered cleared on Female, Spayed appeared, and Intact remained selected on Unknown. |

The dedicated run `pnpm --dir frontend test RecordForm.test.jsx -t MR --maxWorkers 1 --testTimeout 15000` passed all three selected cases. [RecordForm.test.jsx](frontend/src/test/RecordForm.test.jsx)

```jsx
import { render, screen, within } from '@testing-library/react';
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

describe('Record form metamorphic tests', () => {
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
});
```

### Backend relations

The Django run executed all five relations against a freshly migrated in-memory SQLite database. The four clinic and identity comparisons use fictional records from two clinics and two accounts in Clinic A. The persistence comparison uses the same fixture and reads the saved encounter through a second authorized account.

| ID and unit | Source case | Follow-up case | Expected relationship | Actual result |
| --- | --- | --- | --- | --- |
| MR3 Clinic isolation, `GET /api/frontend/visits/` and `GET /api/frontend/dashboard/` | Clinic A creates one scheduled encounter and reads its visit list and upcoming count. | Clinic B creates its own scheduled encounter, then Clinic A reads both results again. | Clinic A's list, dashboard visit rows, and count stay identical. | **Pass.** Both clinics independently counted one upcoming visit. Clinic A's exact list and dashboard rows stayed unchanged. |
| MR4 User activity isolation, `GET /api/frontend/dashboard/` | User A creates a completed visit for Marigold. Their personal list contains that visit. A teammate in the same clinic starts with an empty personal list. | The teammate creates a completed visit for Clover, then User A reloads their dashboard. | The teammate receives their own activity. User A's exact personal list stays unchanged. | **Pass.** The teammate received only the Clover visit. User A retained exactly the original Marigold row. |
| MR6 Authenticated identity, `POST /api/frontend/visits/` | Clinic A's provider submits a valid payload with no clinic or clinician identifier. The API derives both. | Submit the same payload twice, once with Clinic B's ID and once with the teammate's clinician ID. | The supplied identities cannot change either assignment or create a second record. | **Pass.** Source returned HTTP 201. The follow-ups returned HTTP 400 with `clinic_id` and `clinician_id` field errors respectively. The database contained just the correctly assigned source visit. |
| MR7 Dashboard consistency, `GET /api/frontend/dashboard/` | Clinic A has one eligible scheduled encounter and one upcoming row. | The same user creates another eligible visit for a second patient. | The count increases by exactly one. The result contains the original and the new visit IDs. | **Pass.** The upcoming count increased from 1 to 2 and both expected visit IDs were present. |
| MR8 Clinical persistence, `POST /api/frontend/visits/` and `GET /api/frontend/visits/{id}/` | Create a completed checkup containing a presenting concern, exam, diagnostics, assessment, treatment, follow-up, a multiline note, reason, result, pre-visit notes, and an associated owner. | A teammate retrieves the visit by its persisted ID. | Submitted clinical fields, encounter instant, patient, clinic, clinician, and author agree after retrieval. | **Pass.** Every asserted value matched both the create response and the separate retrieval. |

Run only these five relations with the following command. Django's full test discovery also runs this module.

```powershell
.\.venv\Scripts\python.exe manage.py test apps.vert_core.tests_metamorphic --settings=vert.frontend_test_settings --noinput --verbosity 1
```

This command ran five tests with zero failures or errors in 2.637 seconds. The complete script below imports `FinalRecordFixture`, which defines the synthetic records, JSON request helpers, and repeatable timestamps. [Test script](apps/vert_core/tests_metamorphic.py) · [Shared fixture](apps/vert_core/tests_final_records.py#L11) · [Isolated test settings](vert/frontend_test_settings.py)

```python
from django.utils.dateparse import parse_datetime

from .models import Visit
from .tests_final_records import FinalRecordFixture


class RecordMetamorphicTests(FinalRecordFixture):
    def test_mr3_clinic_b_visit_leaves_clinic_a_list_and_count_unchanged(self):
        self.client.force_login(self.provider_a)
        local = self.create_visit(self.pet_a)
        source_list = self.get_data("visits/")
        source_dashboard = self.get_data("dashboard/")
        self.assertEqual([row["id"] for row in source_list], [local["id"]])
        self.assertEqual(source_dashboard["upcoming_visit_count"], 1)

        self.client.force_login(self.provider_b)
        other = self.create_visit(self.pet_b)
        self.assertEqual([row["id"] for row in self.get_data("visits/")], [other["id"]])
        self.assertEqual(self.get_data("dashboard/")["upcoming_visit_count"], 1)
        self.client.force_login(self.provider_a)
        followup_list = self.get_data("visits/")
        followup_dashboard = self.get_data("dashboard/")
        self.assertEqual(followup_list, source_list)
        self.assertEqual(followup_dashboard["upcoming_visits"], source_dashboard["upcoming_visits"])
        self.assertEqual(followup_dashboard["upcoming_visit_count"], source_dashboard["upcoming_visit_count"])

    def test_mr4_teammate_activity_leaves_personal_recents_unchanged(self):
        self.client.force_login(self.provider_a)
        own = self.create_visit(self.pet_a, status="completed", occurred_at=self.now.isoformat())
        source = self.get_data("dashboard/")["recent_records"]
        self.assertEqual([(row["id"], row["record_id"]) for row in source], [(self.pet_a.pk, own["id"])])

        self.client.force_login(self.teammate)
        self.assertEqual(self.get_data("dashboard/")["recent_records"], [])
        teammate_visit = self.create_visit(self.pet_a2, status="completed", occurred_at=self.now.isoformat())
        teammate_recent = self.get_data("dashboard/")["recent_records"]
        self.assertEqual([row["record_id"] for row in teammate_recent], [teammate_visit["id"]])
        self.client.force_login(self.provider_a)
        followup = self.get_data("dashboard/")["recent_records"]
        self.assertEqual(followup, source)

    def test_mr6_request_identity_cannot_change_authenticated_assignment(self):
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

### Phone contact fields

| ID and unit | Source case | Follow-up case | Expected relationship | Observed result |
| --- | --- | --- | --- | --- |
| MR9 · `formatPhone` | Format `2695550100` | Format the dotted, padded, hyphenated, and already formatted versions of the same digits | Every version returns the same display string | **Pass.** Every form produced `(269) 555-0100`, including when formatted twice. |
| MR10 · Telephone field | Type `269` and `269555` in separate trials | Type one additional digit, then press Backspace | Removing the added digit restores the original display across each separator boundary | **Pass.** `(269) 5` returned to `(269`, and `(269) 555-5` returned to `(269) 555`. |
| MR11 · Owner POST, PATCH, and GET | Create an owner with compact US and UK numbers | Edit the same owner with the numbers written with punctuation and spaces | Both request forms and the retrieved row contain the same canonical numbers | **Pass.** The responses and database row held `+12695550100` and `+442079460958`. |

The two React relations run in `pnpm --dir frontend test Phone.test.jsx --maxWorkers 1 --testTimeout 15000`. The API relation runs in `python manage.py test apps.vert_core.tests_phone --settings=vert.frontend_test_settings --noinput --verbosity 2`. [React phone tests](frontend/src/test/Phone.test.jsx) · [Django phone tests](apps/vert_core/tests_phone.py)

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

describe('telephone formatting', () => {
  it('MR9 formats equivalent national inputs identically and idempotently', () => {
    const source = formatPhone('2695550100');
    expect(source).toBe('(269) 555-0100');
    for (const variant of ['269.555.0100', '  (269) 555-0100  ', '269-555 0100', source]) {
      expect(formatPhone(variant)).toBe(source);
    }
  });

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

  it.each([
    ['owner', 'emergency_contact_phone', '+44 20 7946 0958', '+44 20 7946 0958'],
    ['clinic', 'phone', '2695550100', '(269) 555-0100'],
  ])('applies the telephone input behavior to %s %s', async (kind, name, input, expected) => {
    const user = userEvent.setup();
    render(<PhoneInput kind={kind} name={name} />);
    const phone = screen.getByRole('textbox');
    await user.click(phone);
    await user.paste(input);
    expect(phone).toHaveValue(expected);
  });
});
```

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

    def test_clinic_phone_accepts_international_and_can_be_cleared(self):
        self.client.force_login(self.admin)
        result = self.write("post", "clinics/", {
            "name": "Fictional Overseas Clinic", "phone": "+39 02 123456",
        })
        self.assertEqual(result.status_code, 201, result.content)
        clinic = Clinic.objects.get(pk=result.json()["id"])
        path = f"clinics/{clinic.pk}/"
        self.assertEqual(clinic.phone, "+3902123456")
        self.assertEqual(self.client.get(API + path).json()["phone"], "+3902123456")
        bad_edit = self.write("patch", path, {"phone": "+39"})
        self.assertEqual(bad_edit.status_code, 400, bad_edit.content)
        self.assertEqual(set(bad_edit.json()["errors"]), {"phone"})
        cleared = self.write("patch", path, {"phone": None})
        self.assertEqual(cleared.status_code, 200, cleared.content)
        clinic.refresh_from_db()
        self.assertEqual(clinic.phone, "")
```

## 4. Mutation Testing

The runner takes a separate source snapshot, verifies a passing baseline, and applies one first-order mutant at a time. It runs every test in the applicable Django or Vitest suite, restores the file in the snapshot, and verifies the restored suite and original working-tree file hashes. Browser and PostgreSQL suites are independent integration checks.

The Django mutation suite ran against in-memory SQLite. The frontend mutation suite ran under Vitest with jsdom. The entries for M01–M11 retain their initial execution counts. The matrix records the complete phone integration rerun for all 16 mutants.

### Return value replacement

Replace the value returned by the unit.

**M01 · `Access.visits`** [access.py](apps/vert_core/access.py)

Original

```python
return visits.filter(clinic_id=self.clinic_id) if self.clinic_id is not None else visits
```

Mutation

```python
return visits
```

64 cases executed. Outcome **killed**.

### Statement deletion

Delete a validation statement or a call in a chain.

**M02 · `write_visit`** [frontend_api.py](apps/vert_core/frontend_api.py)

Original

```python
if body.get("clinician_id") is not None:
    fixed_association(body, "clinician_id", request.user.pk)
```

Mutation

```python
# Statement deleted
```

64 cases executed. Outcome **killed**.

**M07 · `PetCombobox`** [PetCombobox.jsx](frontend/src/components/PetCombobox.jsx)

Original

```javascript
query?.trim().toLowerCase()
```

Mutation

```javascript
query?.toLowerCase()
```

105 cases executed. Outcome **killed**.

**M08 · `PetCombobox`** [PetCombobox.jsx](frontend/src/components/PetCombobox.jsx)

Original

```javascript
query?.trim().toLowerCase()
```

Mutation

```javascript
query?.trim()
```

105 cases executed. Outcome **killed**.

### Boolean constant replacement

Replace a computed Boolean with a constant.

**M03 · `endpoint.checked`** [frontend_api.py](apps/vert_core/frontend_api.py)

Original

```python
allowed = access.can_write(request, resource)
```

Mutation

```python
allowed = True
```

64 cases executed. Outcome **killed**.

### Predicate replacement

Swap a membership or identity predicate for a broader condition.

**M04 · `personal_recent_records`** [frontend_records.py](apps/vert_core/frontend_records.py)

Original

```python
When(updated_by=request.user, then="updated_at")
```

Mutation

```python
When(updated_by__isnull=False, then="updated_at")
```

64 cases executed. Outcome **killed**.

**M06 · `Pet.clean`** [models.py](apps/vert_core/models.py)

Original

```python
if self.reproductive_status in self.Reproductive.for_sex(self.sex):
```

Mutation

```python
if self.reproductive_status in self.Reproductive.values:
```

64 cases executed. Outcome **killed**.

### Arithmetic expression mutation

Introduce an arithmetic operation that adjusts a computed count.

**M05 · `dashboard`** [frontend_records.py](apps/vert_core/frontend_records.py)

Original

```python
"upcoming_visit_count": len(upcoming_visits),
```

Mutation

```python
"upcoming_visit_count": len(upcoming_visits) + 1,
```

64 cases executed. Outcome **killed**.

### Logical operator replacement

Replace a logical connective in a compound condition.

**M09 · `validReproductiveStatus`** [validation.js](frontend/src/utils/validation.js)

Original

```javascript
sex === 'female' && status === 'spayed'
```

Mutation

```javascript
sex === 'female' || status === 'spayed'
```

105 cases executed. Outcome **killed**.

### Relational operator replacement

Reverse a comparison operator.

**M10 · `validate`** [validation.js](frontend/src/utils/validation.js)

Original

```javascript
field.required &&
      (text === '' || text === null || text === undefined)
```

Mutation

```javascript
field.required &&
      (text !== '' || text === null || text === undefined)
```

105 cases executed. Outcome **killed**.

### Conditional negation

Invert a branch condition.

**M11 · `write_visit`** [frontend_api.py](apps/vert_core/frontend_api.py)

Original

```python
if body.get("clinic_id") is not None:
    fixed_association(body, "clinic_id", assignment.clinic_id)
```

Mutation

```python
if body.get("clinic_id") is None:
    fixed_association(body, "clinic_id", assignment.clinic_id)
```

64 cases executed. Outcome **killed**.

### Phone integration mutants

**M12 · Predicate replacement · `formatPhone`** [phone.js](frontend/src/utils/phone.js)

Original

```javascript
if (start.startsWith('+') && !start.startsWith('+1')) return text;
```

Mutation

```javascript
if (start.startsWith('+') && !start.startsWith('+')) return text;
```

118 cases executed. Outcome **killed**.

**M13 · Return value replacement · `formatPhone`** [phone.js](frontend/src/utils/phone.js)

Original

```javascript
if (national.length > 10) return text;
```

Mutation

```javascript
if (national.length > 10) return national.slice(0, 10);
```

118 cases executed. Outcome **killed**.

**M14 · Statement deletion · `formatPhoneInput`** [ui.jsx](frontend/src/components/ui.jsx)

Original

```javascript
input.setSelectionRange(caret, caret);
```

Mutation

```javascript
// Statement deleted
```

118 cases executed. Outcome **killed**.

**M15 · Predicate replacement · `normalize_phone`** [normalize.py](apps/vert_core/normalize.py)

Original

```python
if re.fullmatch(r"\+1[2-9][0-9]{9}", text):
```

Mutation

```python
if re.fullmatch(r"\+1[0-9][0-9]{9}", text):
```

67 cases executed. Outcome **killed**.

**M16 · Relational operator replacement · `formatPhone`** [phone.js](frontend/src/utils/phone.js)

Original

```javascript
if (national.length <= 3)
```

Mutation

```javascript
if (national.length < 3)
```

118 cases executed. Outcome **killed**.

### Mutant-to-test-case matrix

This matrix records the full rerun after integrating the phone change. A case ID in a row failed with that mutant and passed in its baseline. Case IDs from the original run are retained.

| Mutant | Outcome | Cases run | Killing case IDs |
| --- | --- | --- | --- |
| M01 | killed | 67 | T17, T22 |
| M02 | killed | 67 | T25, T28 |
| M03 | killed | 67 | T21, T23, T24 |
| M04 | killed | 67 | T19, T27 |
| M05 | killed | 67 | T18, T24, T26, T29 |
| M06 | killed | 67 | T20 |
| M07 | killed | 118 | T08 |
| M08 | killed | 118 | T07, T12 |
| M09 | killed | 118 | T09 |
| M10 | killed | 118 | T01, T02, T03, T04, T05, T06, T10, T11, T12, T13, T14, T15, T16, T30, T31 |
| M11 | killed | 67 | T28 |
| M12 | killed | 118 | T32 |
| M13 | killed | 118 | T33 |
| M14 | killed | 118 | T34 |
| M15 | killed | 67 | T35 |
| M16 | killed | 118 | T34, T36 |

| Case ID | Test case |
| --- | --- |
| T01 | `App.test.jsx > provider navigation and integration states preserves registration fields on a validation error and confirms a retried request` |
| T02 | `App.test.jsx > provider navigation and integration states replaces a stale connection error when the login service becomes reachable` |
| T03 | `App.test.jsx > provider navigation and integration states validates login, handles auth failures, and never stores credentials` |
| T04 | `RecordForm.test.jsx > medication name selection keeps the saved name and classification on edit without calling the catalog` |
| T05 | `RecordForm.test.jsx > medication name selection passes the signed FDA selection with the name and visit to the save service` |
| T06 | `RecordForm.test.jsx > medication name selection saves a manually entered name during a catalog outage` |
| T07 | `RecordForm.test.jsx > record relationships and historical values MR1 preserves pet matches for an equivalent query` |
| T08 | `RecordForm.test.jsx > record relationships and historical values MR2 preserves pet matches for an equivalent query` |
| T09 | `RecordForm.test.jsx > record relationships and historical values MR5 swaps sex-specific status choices and keeps shared choices` |
| T10 | `RecordForm.test.jsx > record relationships and historical values preserves an unknown adoption value when editing other pet fields` |
| T11 | `RecordForm.test.jsx > record relationships and historical values requires a clinic when a global administrator can choose multiple clinics` |
| T12 | `RecordForm.test.jsx > record relationships and historical values saves only a selected pet and displays the assigned clinic and clinician as read-only` |
| T13 | `RecordForm.test.jsx > record save confirmation navigates only after an actual saved-record response from the service` |
| T14 | `RecordForm.test.jsx > record save confirmation opens edit fields only after a delayed record has populated the draft` |
| T15 | `RecordForm.test.jsx > record save confirmation preserves input on a server field error and does not navigate` |
| T16 | `RecordForm.test.jsx > record save confirmation rejects an unconfirmed response` |
| T17 | `apps.vert_core.tests.RecordScopeTests.test_provider_sees_only_clinic_records` |
| T18 | `apps.vert_core.tests_final_records.FinalRecordRegressionTests.test_dashboard_counts_distinct_recent_clinic_patients_and_reacts_to_status_changes` |
| T19 | `apps.vert_core.tests_final_records.FinalRecordRegressionTests.test_recent_activity_respects_reassigned_clinic_access_and_session_switch` |
| T20 | `apps.vert_core.tests_final_records.FinalRecordRegressionTests.test_reproductive_status_validates_create_and_edit_and_preserves_history` |
| T21 | `apps.vert_core.tests_final_records.FinalRecordRegressionTests.test_visit_creation_requires_an_approved_active_clinic_and_clinical_reason` |
| T22 | `apps.vert_core.tests_final_records.FinalRecordRegressionTests.test_visit_management_uses_visit_clinic_and_preserves_author_on_teammate_edit` |
| T23 | `apps.vert_core.tests_frontend_records.FrontendRecordTests.test_access_requires_approval_and_admin_can_choose_any_clinic` |
| T24 | `apps.vert_core.tests_frontend_records.FrontendRecordTests.test_full_provider_to_owner_workflow_with_signed_medication_selection` |
| T25 | `apps.vert_core.tests_frontend_records.FrontendRecordTests.test_validation_and_relationships_reject_invalid_or_unscoped_writes` |
| T26 | `apps.vert_core.tests_metamorphic.RecordMetamorphicTests.test_mr3_clinic_b_visit_leaves_clinic_a_list_and_count_unchanged` |
| T27 | `apps.vert_core.tests_metamorphic.RecordMetamorphicTests.test_mr4_teammate_activity_leaves_personal_recents_unchanged` |
| T28 | `apps.vert_core.tests_metamorphic.RecordMetamorphicTests.test_mr6_request_identity_cannot_change_authenticated_assignment` |
| T29 | `apps.vert_core.tests_metamorphic.RecordMetamorphicTests.test_mr7_eligible_local_visit_adds_one_to_upcoming_count` |
| T30 | `validation.test.js > record input integrity checks confirmation without trimming passwords` |
| T31 | `validation.test.js > record input integrity requires identity and validates email without changing input` |
| T32 | `Phone.test.jsx > telephone formatting formats or preserves +39 02 123456 as +39 02 123456` |
| T33 | `Phone.test.jsx > telephone formatting formats or preserves 26955501009 as 26955501009` |
| T34 | `Phone.test.jsx > telephone formatting moves the caret past generated punctuation on Backspace and can clear the whole number` |
| T35 | `apps.vert_core.tests_phone.PhoneRecordTests.test_invalid_phone_values_leave_saved_record_intact` |
| T36 | `Phone.test.jsx > telephone formatting MR10 typing then backspacing one digit restores the value across separator boundaries` |

## 5. Mutation Testing Summary

| Generated | Valid | Killed | Survived | Equivalent | Invalid | Timed out | Score |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 16 | 16 | 16 | 0 | 0 | 0 | 0 | 100.0% |

Mutation score = killed ÷ valid, non-equivalent mutants = 16 ÷ 16 = 100.0%.

The initial report recorded 11 of 11 killed. The phone follow-up reran those 11 and added five mutants covering international prefixes, excess digits, cursor handling, backend validation, and formatting boundaries.

Passing baseline and restored suites each ran 67 Django cases and 118 Vitest cases. The two runners verified matching source hashes.

The sample targets these changes and adjacent controls. Absolute count assertions catch offsets that an increment-only test could miss. The phone tests check input before saving and canonical values after saving, which catches mutations that alter or silently repair invalid input.

## 6. Implementation Verification

Before the changes, Django chose recent patient records from all records the account could read. Clinicians in the same clinic could receive each other's recent activity. The feed now uses the signed-in account's recorded authorship and latest edits.

| Change | Verification |
| --- | --- |
| 1. Reproductive status | Male and Female offer the appropriate procedure, with Intact and Unknown shared. Unspecified and Unknown sex allow the shared choices. A sex change clears an incompatible selection. The API rejects new incompatible pairs. Migration `0022` permits Spayed and retains historical values. |
| 2. Dashboard statistics | The API returns the number of eligible future visits and the distinct number of authorized patients changed in the last 30 days. Pending and archived access is excluded. Tests compare exact counts and check increments, changes in visit eligibility, and clinic isolation. |
| 3. Recent Patient Records | The feed attributes creation and latest edits to the signed-in account, applies current record visibility, and shows up to five patient rows from the last 30 days. The browser checks the empty state and account switching. |
| 4. Visit patient selection | Search matches name, owner and patient identifiers, and visible microchip and phone information. A match supplies a trusted record ID for backend validation. Tests cover empty results, replacing the selection, and blocking unselected text. |
| 5. Visit clinic | The form displays the approved clinic for ordinary clinicians. Django derives the assignment and refuses a conflicting ID. An unassigned, pending, or archived clinic blocks creation. Administrators can use their existing active-clinic selection. |
| 6. Visit clinician | The form displays the signed-in user. Django uses the account from the session and rejects a conflicting ID. Edits preserve the original clinician and the original record author. |
| 7. Clinic visit management | Clinic scope applies to the list, its client-side search, dashboard, record detail, and mutations. Django tests use fictional records spanning two clinics, a teammate, and direct list/detail/write requests. Pet-owner reads continue through existing patient-ownership permissions. |
| Phone formatting follow-up | The shared owner, emergency contact, and clinic telephone fields format national and `+1` numbers as users type. Other explicit country codes retain their typed display. Extra digits and letters remain visible for Django validation. Chrome verified Backspace past generated punctuation and saved values through a reload and subsequent edit. |

## 7. Requirements Traceability

The FR identifiers below come from the existing [SRS coverage table](MVP_REQUIREMENTS_COVERAGE.md). The MR identifiers denote tests.

| Existing SRS requirement | Implementation | Verification |
| --- | --- | --- |
| FR 2 · Login and authorization | [access.py](apps/vert_core/access.py), [frontend_api.py](apps/vert_core/frontend_api.py) | MR3, MR6, R5, R7, E1, E2 |
| FR 4 · Clinic information | [frontend_records.py](apps/vert_core/frontend_records.py), [RecordForm.jsx](frontend/src/forms/RecordForm.jsx), [phone.js](frontend/src/utils/phone.js) | MR6, R4, R5, R9 |
| FR 5 · Pet owner profile | [ui.jsx](frontend/src/components/ui.jsx), [phone.js](frontend/src/utils/phone.js), [normalize.py](apps/vert_core/normalize.py) | MR9–MR11, R9, E3 |
| FR 6 and FR 7 · Pet profile and maintenance | [models.py](apps/vert_core/models.py), [0022 migration](apps/vert_core/migrations/0022_pet_spayed_reproductive_status.py), [RecordForm.jsx](frontend/src/forms/RecordForm.jsx) | MR5, R1, R8, E1 |
| FR 8 · Dashboard and lookup | [Dashboard.jsx](frontend/src/pages/Dashboard.jsx), [frontend_records.py](apps/vert_core/frontend_records.py), [PetCombobox.jsx](frontend/src/components/PetCombobox.jsx) | MR1, MR2, MR3, MR4, MR7, R2–R4 |
| FR 9 and FR 10 · Visit creation and documentation | [frontend_api.py](apps/vert_core/frontend_api.py), [RecordForm.jsx](frontend/src/forms/RecordForm.jsx), [access.py](apps/vert_core/access.py) | MR3, MR6, MR8, R5–R7, E1 |
| FR 13 · Input integrity | [models.py](apps/vert_core/models.py), [validation.js](frontend/src/utils/validation.js), [frontend_api.py](apps/vert_core/frontend_api.py), [normalize.py](apps/vert_core/normalize.py) | MR5, MR6, MR11, R1, R4, R5, R9 |
| FR 14 · Audit trail | [models.py](apps/vert_core/models.py), [frontend_records.py](apps/vert_core/frontend_records.py) | MR4, R3, R6, E1 |

Proposed acceptance identifiers `VERT-FINAL-1` through `VERT-FINAL-7` refer in order to the seven changes in Section 6. These identifiers supplement the existing SRS without changing it.

| Test ID | Regression or browser check |
| --- | --- |
| R1 | `test_reproductive_status_validates_create_and_edit_and_preserves_history` |
| R2 | `test_dashboard_counts_distinct_recent_clinic_patients_and_reacts_to_status_changes` |
| R3 | `test_recent_activity_respects_reassigned_clinic_access_and_session_switch` |
| R4 | `test_visit_picker_options_are_scoped_and_include_patient_and_owner_identifiers` and the RecordForm selected-pet test |
| R5 | `test_visit_creation_requires_an_approved_active_clinic_and_clinical_reason` |
| R6 | `test_visit_management_uses_visit_clinic_and_preserves_author_on_teammate_edit` |
| R7 | `test_admin_can_choose_visit_clinic_and_staff_visits_use_the_staff_account` |
| R8 | `test_spayed_migration_keeps_historical_reproductive_status_values` |
| R9 | Phone formatting and cursor regressions in [Phone.test.jsx](frontend/src/test/Phone.test.jsx) and field-level validation and persistence in [tests_phone.py](apps/vert_core/tests_phone.py) |
| E1 | Full-stack provider and linked-owner workflow in [live.spec.js](frontend/e2e/live.spec.js) |
| E2 | Cross-clinic role and Visits search checks in [compose.spec.js](frontend/e2e/compose.spec.js) |
| E3 | Phone formatting, Backspace, validation, and persisted phone values in [compose.spec.js](frontend/e2e/compose.spec.js) |

## 8. Limitations

- The [integration handoff](BACKEND_INTEGRATION_TODO.md) leaves the emergency cross-clinic approval process open. This work preserves the existing access policy and verifies administrator and linked-owner exceptions where they apply.
- Personal activity draws on creation and latest-editor metadata. Intermediate edits can age out when another account edits the same record. The 30-day window and five-row display cap make the feed a view of recent activity.
- Visit search operates on the authorized response in the browser. The existing Visits directory has no pagination. Large-dataset performance, production HTTPS and hosted email delivery were outside this test run.
- Phone validation applies VERT's existing national and international number-shape rules. The follow-up exercised US, UK, and Italian fixtures. Country-specific numbering plans and actual phone ownership were outside the test scope.

### Reproduce locally

From the repository root, use the dependencies in [readme.md](readme.md) and run the isolated suites. Chrome must be installed for the Playwright command.

```powershell
python -m pip install -r requirements.txt
pnpm --dir frontend install --frozen-lockfile
python manage.py check --settings=vert.frontend_test_settings
python manage.py makemigrations --check --dry-run --settings=vert.frontend_test_settings
python manage.py test --settings=vert.frontend_test_settings --noinput
python manage.py test apps.vert_core.tests_metamorphic --settings=vert.frontend_test_settings --noinput
pnpm --dir frontend test --maxWorkers 1 --testTimeout 15000
pnpm --dir frontend lint
pnpm --dir frontend build
$env:PLAYWRIGHT_CHANNEL = 'chrome'
pnpm --dir frontend test:e2e provider.spec.js --output ../.backend-test/provider-results
python scripts/mutation_test.py --suite all
```

The phone verification ran Django locally and Vitest in the existing Linux frontend stage. The runner copies the source snapshot into each temporary container and disables its network.

```powershell
python scripts/mutation_test.py --suite django --output .backend-test/phone-mutation-django.json
docker build --target frontend --tag vert-jakestest:phone-mutation-frontend .
python scripts/mutation_test.py --suite frontend --frontend-image vert-jakestest:phone-mutation-frontend --output .backend-test/phone-mutation-frontend.json
```

To run the phone browser case against a fresh, separate Compose stack, use the following PowerShell commands from the repository root. The development template seeds the fictional `vert` clinician.

```powershell
$env:VERT_HTTP_PORT = '18089'
$env:VERT_DOCKER_IMAGE = 'vert-jakestest:phone-qa'
docker compose -p vertphoneqa up --build -d
docker compose -p vertphoneqa run --rm migrate python manage.py test --settings=vert.settings_owner --noinput --verbosity 1
$env:PLAYWRIGHT_CHANNEL = 'chrome'
$env:VERT_COMPOSE_BROWSER_URL = 'http://127.0.0.1:18089'
pnpm --dir frontend test:e2e compose.spec.js --grep 'phone formatting' --output ../.backend-test/phone-browser-results
```

To run the application, use `docker compose up --build` and open the loopback address `http://127.0.0.1:8000`. Use a separate Compose project and fictional accounts for tests that write records.

```powershell
$env:VERT_HTTP_PORT = '18087'
$env:VERT_DOCKER_IMAGE = 'vert-jakestest:final-qa'
$env:VERT_CONSOLE_EMAIL = 'True'
docker compose -p vertfinalqa config --quiet
docker compose -p vertfinalqa up --build -d
docker compose -p vertfinalqa exec web python manage.py seed_demo
docker compose -p vertfinalqa exec web python manage.py createsuperuser --username compose_review_admin
docker compose -p vertfinalqa run --rm migrate python manage.py test --settings=vert.settings_owner --noinput
docker compose -p vertfinalqa run --rm migrate python manage.py migrate --check --settings=vert.settings_owner
$env:VERT_COMPOSE_BROWSER_URL = 'http://127.0.0.1:18087'
$env:VERT_COMPOSE_DEMO_PASSWORD = Read-Host 'Isolated demo account password'
$env:VERT_COMPOSE_ADMIN_PASSWORD = Read-Host 'Isolated Compose review admin password'
$env:VERT_COMPOSE_RECEIPT = Join-Path (Get-Location) '.backend-test/final-browser-receipt.json'
$env:VERT_COMPOSE_TEST_CONSOLE_EMAIL = '1'
pnpm --dir frontend test:e2e compose.spec.js --grep-invert 'after a Compose restart' --output ../.backend-test/compose-results
docker compose -p vertfinalqa down
docker compose -p vertfinalqa up -d
$env:VERT_COMPOSE_RESTART_CHECK = '1'
pnpm --dir frontend test:e2e compose.spec.js --grep 'after a Compose restart' --output ../.backend-test/restart-results
```

The full-stack fixture test uses a separate loopback PostgreSQL database configured according to [DATABASE.md](DATABASE.md). Launch `python -m scripts.e2e_backend` after migrating and seeding this database. In the Playwright terminal, use the same database configuration and set `VERT_E2E_PASSWORD` to the fictional demo password and `VERT_E2E_PYTHON` to the Python executable. Set `VERT_COMPOSE_BROWSER_URL` to the fixture server URL if Django is serving the built frontend. The optional `VERT_E2E_DJANGO_PORT` lets the fixture server use a different loopback port. Run `pnpm --dir frontend test:e2e live.spec.js --output ../.backend-test/live-results`. The fixture server supplies a deterministic medication lookup response and uses real React, Django, session auth, and PostgreSQL for the workflow.

## 9. Conclusion

The phone change passed validation, cursor, persistence, and compatibility checks. All 11 metamorphic relations passed. The suites killed 16 of 16 valid mutants. The prior VERT features and tests remain in the local working tree.
