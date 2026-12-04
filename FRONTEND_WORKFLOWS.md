# VERT frontend workflow review

**Real Chrome** denotes automated browser checks using the built React app, Django, and PostgreSQL in Docker Compose. Clinical writes and approval tests used a separate database with fictional records. **Browser with fixtures** denotes Playwright checks with mocked API responses or the read-only sample preview. Django and Vitest results are recorded separately in the [verification record](TESTING_RESULTS.md).

| Page or workflow | Backend connection | Browser verification | Result or remaining issue |
| --- | --- | --- | --- |
| `/login`, valid and invalid sign-in | Django/allauth and PostgreSQL | Real Chrome | Passed. Username or email works. Invalid credentials display the sign-in error. |
| Sign out and protected routes | Django session and React route guard | Real Chrome | Passed. Sign-out clears the session and a protected URL redirects to login. |
| `/register`, submit provider request | Django/allauth, pending profile, requested clinic | Real Chrome | Passed. Request returned 202 and the confirmation explained review. |
| Pending provider dashboard and account | Session status and server-side record permissions | Real Chrome for dashboard and API, Vitest for Account | Passed. A pending applicant signed in and could not load record options. |
| Approve a pending provider | Django superuser admin | Real Chrome | Passed. Selecting an active clinic and provider role enabled clinic access after reload. |
| `/forgot-password` and `/reset-password` | Django password reset | Real Chrome, including the console-email link and new sign-in | Passed with the local console email configuration. Hosted email and end-user delivery require deployment setup. |
| `/`, dashboard | Scoped patients, clinical activity, owners and scheduled visits API | Real Chrome | Passed for authenticated load and patient lookup. |
| Dashboard lookup and directory search | Filters authorized API data | Real Chrome | Passed for patient and owner lookup. |
| `/owners`, owner directory and detail | Owner lists, contact record and pets API | Real Chrome | Passed for authorized listing, details and reload. |
| `/owners/new`, create owner | Owner write API | Real Chrome and Vitest | Passed for a clinic provider. Multiple-clinic administrator selection also has a component test. |
| `/owners/:id/edit`, edit owner | Versioned owner update | Real Chrome | Passed after fixing the edit-loading race. Contact changes survived refresh and restart. |
| Owner archive | DELETE archive API | Real Chrome | Passed for an owner with no active pet links. Dependency and permission rules also have backend tests. |
| `/pets` and `/pets/:id`, directory and detail | Patient, ownership, findings, visits and medication API | Real Chrome | Passed for authorized patients and completed procedure links. |
| `/pets/new` and `/pets/:id/edit` | Patient create and versioned update | Real Chrome | Passed. Breed, ownership and linked records persisted. |
| Reassign a primary owner | Patient update and ownership history | Real Chrome | Passed with two fictional owners in the same clinic. |
| Pet archive | DELETE archive API | Real Chrome | Passed. The archived patient was removed from normal detail access. |
| `/clinics` and `/clinics/:id` | Scoped clinic read API | Real Chrome | Passed for the development clinic. The veterinarian's clinic information remained read-only. |
| `/clinics/new` and `/clinics/:id/edit` | Clinic create and update for app administrators | Real Chrome | Passed for both actions using the fictional app administrator. |
| `/visits` and `/visits/:id` | Encounter list and clinical documentation API | Real Chrome | Passed. The visit directory opened the correct patient encounter. |
| `/visits/new` and `/visits/:id/edit` | Encounter create and versioned update | Real Chrome | Passed for a checkup and a completed procedure with no clinician selected. |
| Visit archive | DELETE archive API | Real Chrome | Passed for a visit without active medication dependencies. |
| `/medications/new`, open the list | Django catalog and live openFDA suggestions | Real Chrome | Passed with the local imported catalog empty. |
| Medication search, select and save | Live openFDA and signed selection saved in PostgreSQL | Real Chrome | Passed for Carprofen, including the badge, save, refresh and restart. |
| Manual medication entry and lookup failures | Medication write API with optional catalog selection | Real Chrome for manual entry, fixture tests for failures | Passed. The app accepts manual names and reports catalog outages. |
| `/medications/:id` and `/medications/:id/edit` | Versioned medication update and retained FDA provenance | Real Chrome | Passed. An inactive status persisted with the FDA selection intact. |
| Medication archive | DELETE archive API | Real Chrome | Passed. The archived manual entry was unavailable through its normal detail endpoint. |
| Read-only pet owner | Scoped owner, pet, visit and medication APIs | Real Chrome and Django tests | Passed. The owner viewed an owned pet, received a 403 for a write, and could not read the other clinic's patient. |
| Cross-clinic provider access | Django clinic scoping | Real Chrome and Django tests | Passed. A veterinarian at the demo clinic could not read the development clinic's patient. |
| `/account` | Django session identity and role | Real Chrome | Passed for the default veterinarian. Pending account rendering also has a component test. |
| Mobile navigation and saved link order | React navigation, session scope and browser preferences | Real Chrome for mobile navigation, browser with fixtures for reordering | Passed. The rebuilt app opened its clinic directory at mobile width. Link order is a browser-local preference. |
| `/preview/` and preview detail/forms | Fictional fixtures and disabled writes | Real Chrome and browser with fixtures | Passed. Preview loads without login and Save remains disabled. |
| Pet photo review | Browser-local selection | Browser with fixtures | Passed for selection. Authorized storage and upload are open. |
| Note attachments | Browser-local selection and removal | Browser with fixtures | Passed for both controls. Storage, upload and retention are open. |
| `/audit` | Route guard and clinical timestamps. Event feed pending. | Real Chrome as veterinarian and backend authorization tests | Guard passed. An audit history service and retention policy remain open. |
| Unmatched page | React not-found route | Real Chrome | Passed. The fallback rendered for an unmatched URL. |
| Vaccination entry | Pending project scope | Audit only | The active app has visits, checkups and procedures. Vaccination-specific entry remains a team decision. |

[Approval and deployment decisions](BACKEND_INTEGRATION_TODO.md)
