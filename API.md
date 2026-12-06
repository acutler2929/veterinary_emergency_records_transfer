# VERT API

The React application uses same-origin Django session cookies. Record endpoints are under `/api/frontend/` and use trailing slashes. Send mutation data as an `application/json` object with the session's current `X-CSRFToken` header. IDs in responses are integers. Relationship inputs also accept strings containing an integer. Every response from the auth and record endpoints disables browser caching.

This contract follows the record paths and view names from `database-dev`. The API uses the branch's service and serializer modules with explicit approval, clinic scope, record versions, archive operations, and FDA selection support.

## Authentication and access

| Request | Body | Successful response |
| --- | --- | --- |
| `GET /api/frontend/session/` | None | `200` session object and CSRF cookie |
| `POST /api/frontend/login/` | `{"login":"demo_provider","password":"your local test password"}` | `200` authenticated session with rotated CSRF token |
| `POST /api/frontend/logout/` | `{}` | `200` anonymous session |
| `POST /api/frontend/register/` | `{"name":"First Last","email":"provider@example.test","clinic_id":"Requested clinic","password":"<password>","confirm_password":"<password>"}` | `202` with `confirmed`, `status: "pending"`, and a review message |

An anonymous session looks like this.

```json
{"user":null,"role":null,"permissions":{},"csrf_token":"<token>","login_label":"Username or email"}
```

The authenticated `user` has `id`, `username`, `name`, `email`, and `role`. The session's `permissions` includes `dashboard_read` and keys such as `owners_read`, `owners_create`, and `owners_edit`. A signed-in account without approved access has a null effective role and empty permissions. A provider awaiting review also receives `enrollment_status: "pending"`. Registration leaves the applicant signed out and accepts a requested clinic label for review. A superuser assigns the verified clinic and provider role in Django admin. An additional allauth step returns `409` with a `continue_url` under `/accounts/`.

| Effective role | Record scope |
| --- | --- |
| `admin` | Approved administrators and active Django superusers have access to all active records and can create or edit clinics. |
| `veterinarian`, `clinic_staff` | Approval and an active assigned clinic are required. Providers can read and modify that clinic's owners, pets, visits, and medications. They can read their clinic's contact details. |
| `pet_owner` | Approval and a linked, active owner record are required. Owners can read their own profile and the medical history of pets with an active ownership link. On a shared pet, the owner-facing response includes only the signed-in owner's contact information. |

A superuser links sign-in accounts to owner records and approves or assigns profiles through Django Admin. Creating an owner through the record API creates a contact record. The system requires an explicit administrative account link for that owner to sign in and see pets. The browser's read-only flow starts at the dashboard, owner directory, or patient directory and links to permitted pet, visit, and medication details.

## Record requests

| Resource | Collection | Detail | Archive rule |
| --- | --- | --- | --- |
| Owners | `GET, POST /api/frontend/owners/` | `GET, PATCH, DELETE /api/frontend/owners/{id}/` | Reassign or archive any active associated pets first. |
| Pets | `GET, POST /api/frontend/pets/` | `GET, PATCH, DELETE /api/frontend/pets/{id}/` | Archiving hides the pet and its associated history from active lists and details. |
| Clinics | `GET, POST /api/frontend/clinics/` | `GET, PATCH /api/frontend/clinics/{id}/` | Clinic archiving is outside the record API. |
| Visits | `GET, POST /api/frontend/visits/` | `GET, PATCH, DELETE /api/frontend/visits/{id}/` | Reassociate, unlink, or archive any active associated medications first. |
| Medications | `GET, POST /api/frontend/medications/` | `GET, PATCH, DELETE /api/frontend/medications/{id}/` | Can be archived independently or made inactive. Inactive entries remain in the record's history. |

Collection reads return JSON arrays. Single-record reads and successful writes return the corresponding detail object. Create returns `201` and update returns `200`. Record objects include `id`, `updated_at`, and `permissions` with `update`, `edit`, and `archive` booleans.

Send only fields to change on `PATCH`. Include the prior response's `updated_at` to detect competing edits and receive `409` if the record changed. `DELETE` archives rather than permanently deleting. Its optional body accepts the prior `updated_at` as well. A successful archive returns `200` and `{"id":42,"archived_at":"2026-12-02T14:30:00Z"}`.

Malformed requests and field validation failures return `400`, typically with `{"message":"Check the highlighted fields.","errors":{"name":["This field is required."]}}`. A missing session returns `401`, unapproved access or a forbidden write returns `403`, and an unavailable, archived, or out-of-scope record returns `404`. CSRF failures also return `403`. Archive prerequisites, conflicting writes, and stale versions return `409`. Write bodies are limited to 64 KiB.

### Owners

An owner create request requires `first_name` and `last_name`. Optional inputs are `phone`, `email`, `address`, `emergency_contact_name`, `emergency_contact_phone`, `notes`, and `clinic_id`. A provider's clinic is assigned automatically. An administrator can specify a clinic, with automatic assignment when one active clinic exists. The API stores explicit international phone numbers in E.164 format and adds `+1` to a 10-digit US number.

```json
{"first_name":"Pat","last_name":"Taylor","phone":"269-555-0100","email":"pat@example.test","emergency_contact_name":"Alex Taylor","emergency_contact_phone":"+12695550101"}
```

The response includes the owner fields, `id`, display `name`, `clinic_id`, version, and permissions. Owner details add authorized `pets` summaries, including pet IDs, names, species, and primary owner information where visible.

### Pets

A pet create request requires `owner_id`, `name`, and `species`. The primary owner must be in the pet's clinic. A provider's clinic is assigned automatically. An administrator can specify `clinic_id`; otherwise the owner's active clinic is used when available. Setting a new primary owner archives the former primary relationship and leaves other active relationships intact.

Optional fields include `breed`, `sex`, `date_of_birth` (`YYYY-MM-DD`), `is_birth_date_estimated`, `age`, `weight_lbs`, `adopted` (boolean or null for dogs), `reproductive_status`, `color_markings`, `microchip_status`, `microchip_id`, `notes`, and `critical`. A supplied microchip ID is normalized to uppercase and requires 9–15 letters or digits.

`reproductive_status` accepts `intact` or `unknown` for any sex, `neutered` for `male`, and `spayed` for `female`. An unchanged historical sex and status pair can stay on an existing record during an unrelated edit.

```json
{
  "owner_id": 42,
  "name": "Pepper",
  "species": "dog",
  "date_of_birth": "2022-04-15",
  "is_birth_date_estimated": true,
  "weight_lbs": "24.50",
  "critical": {
    "allergies": {"state":"recorded","text":"First recorded finding\nSecond recorded finding"},
    "chronic_conditions": {"state":"unknown"},
    "procedures": {"state":"absent"}
  }
}
```

Clinical recording states are `unknown`, `absent`, and `recorded`. A recorded finding requires text. Each allergy or chronic condition uses one line of up to 150 characters. Procedure history can use free text and procedure encounters can be recorded separately as visits. Pet details return the same clinical data with scoped `ownerships`, `visits`, and `medications`. The active-medication finding is recorded when an active entry exists and unknown otherwise.

### Clinics

An administrator can create a clinic with `name` plus optional `address` and `phone`, for example `{"name":"Demo Clinic","phone":"+12695550102"}`. The response contains those fields plus `id`, `updated_at`, and permissions. Providers can read their assigned clinic. Pet owner sessions have an empty clinic directory.

### Visits

A visit create request requires `pet_id`, an ISO 8601 `occurred_at` timestamp with a time zone, and `reason` or a nonempty `presenting_concern`. The server assigns a provider's approved active clinic and the signed-in account as clinician and author. A supplied provider `clinic_id` or `clinician_id` must match the server assignment. An authorized administrator can select the pet's active managing clinic, with automatic assignment when one active clinic exists. `brought_in_by_id` can refer to an active associated owner. `entry_type` supports `visit`, `checkup`, and `procedure`. Statuses are `scheduled`, `checked_in`, `in_progress`, `completed`, and `cancelled`.

```json
{
  "pet_id": 43,
  "occurred_at": "2026-12-02T13:30:00-05:00",
  "entry_type": "checkup",
  "status": "completed",
  "reason": "Annual checkup",
  "examination_findings": "Fictional finding",
  "diagnostic_results": "Fictional result",
  "assessment": "Provider-authored assessment",
  "treatment": "Provider-authored treatment",
  "follow_up": "Provider-authored follow-up"
}
```

Other writable fields are `result`, `pre_visit_notes`, `presenting_concern`, and `notes`. Visit details include encounter and clinical fields, pet, clinic, and clinician display names, `author`, version, permissions, and associated medications. The response includes `brought_in_by_id` when that owner is visible to the requester. The pet, clinic, clinician, and original author are fixed after creation. Provider visit lists and details require access to both the visit's clinic and its patient.

### Medications

A medication create request requires `pet_id` and `directions`, plus a manual `name` or a signed catalog selection. `visit_id` is optional and must belong to the same pet when provided. `status` is `active` or `inactive` and defaults to `active`. `started_on` and `ended_on` are optional dates. The pet association is fixed after creation.

```json
{"pet_id":43,"visit_id":44,"catalog_id":"<id returned by the catalog>","directions":"Provider-entered directions","status":"active"}
```

The detail response includes the record fields, IDs, dates, display status, `active`, and persisted `catalog_source`, `catalog_reference`, `active_ingredient`, `fda_application_number`, `clinical_attention`, and `clinical_attention_label`. Updates without a new catalog selection preserve FDA metadata as long as the name stays the same. To retrieve medications for one pet, use `GET /api/frontend/medications/?pet_id=43` or read the pet detail.

### Dashboard and options

| Request | Successful `200` response |
| --- | --- |
| `GET /api/frontend/dashboard/` | `patients`, `recent_records`, `upcoming_visits`, and `owners` contain only scoped records. `upcoming_visit_count` counts future scheduled, checked-in, and in-progress visits. `recent_record_count` counts distinct visible patients whose profile, visit, or medication changed in the last 30 days. Up to five personal `recent_records` include their patient summary and `record_kind`, `record_id`, `record_label`, and `last_record_at` for the signed-in user's newest attributable change within the same period. The audit fields track the creator and latest editor. `latest_clinical_activity` is null or `{type,id,name,date}` for that user's newest attributable visit or medication change. |
| `GET /api/frontend/options/` | `owners`, `pets`, `clinics`, `clinicians`, and `visits` contain scoped relationship choices with `id` and display fields. `visit_assignment` contains `clinic_id`, `clinic_name`, `clinician_id`, and `clinician_name` when a visit can be created. Its clinic fields are null when an administrator must choose an active clinic. The entire assignment is null when no active authorized clinic or write access is available. `species`, `sex`, `reproductive_statuses`, `microchip_statuses`, `health_states`, `entry_types`, `visit_statuses`, and `medication_statuses` contain `{value,label}` choices. |

The dashboard includes unique `upcoming_pets` and `upcoming_owners` summaries for the pets in `upcoming_visits` and their visible active ownerships. Pass an optional `clinic_id` to limit upcoming visits, their count, and their related records to a clinic the account can access.

## FDA catalog

Authenticated clients can request `GET /api/medications/catalog/?q=search+term`. Add `exact=1` for an exact lookup. Opening the picker with an empty query can return cached openFDA ingredient suggestions alongside imported Green Book rows. Typed terms with at least two characters use live openFDA search. A one-character term only checks imported Green Book rows. A successful response looks like this.

```json
{
  "results": [
    {
      "id": "<opaque signed selection>",
      "name": "Example veterinary medication",
      "active_ingredient": "Example ingredient",
      "fda_application_number": "",
      "catalog_source": "openfda",
      "clinical_attention": "NOT_REVIEWED"
    }
  ]
}
```

The response may include a `warning` when live search fails but local matches are available. A failed upstream search with no local matches returns `503` with `message`. A successful search with no matches returns `200` with an empty result array. The selected `id` can be sent as `catalog_id` to save the canonical FDA metadata without a second network request.

Live openFDA results use product names and ingredients from veterinary adverse-event reports. FDA application numbers can come from imported Green Book entries. [Animal and Veterinary Adverse Events endpoint](https://open.fda.gov/apis/animalandveterinary/event/)

The preserved classification labels are High clinical attention, Additional review, Routine, and Not reviewed. New entries default to Not reviewed. Clinical review requires an agreed project policy.
