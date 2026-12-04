# VERT integration handoff

JakesTest incorporates the Gage database schema, normalization, record services, serializers, and API routes from database-dev. The integrated React forms use the same authenticated endpoints and retain medication search, provider workflows, and the read-only owner experience. [Local setup](readme.md) · [API contract](API.md) · [Database runbook](DATABASE.md)

## Access and record policy

- Active veterinarians and clinic staff with a current approval and an active clinic can read and maintain that clinic's records. Approved administrators have global record access. An approved pet owner linked to an active owner profile can read their own contact record and records for pets they actively own. Shared ownership does not expose other owners' private contact information. New and unapproved accounts have no record access.
- Provider registration records a requested clinic and allows email sign-in while approval is pending. A Django superuser verifies the request and assigns the actual clinic and provider role. This local enrollment workflow still requires team approval. [Approval steps](readme.md#approve-a-provider)
- Archiving keeps database rows and removes them from normal views. Reassign or archive an owner's active pets before archiving the owner. Remove a visit's association from its medications or archive them before archiving the visit.
- The migration uses the Gage schema as its base and retains the React record extensions for managing clinic, optional birth date and age, adoption, procedure notes, ownership history, and FDA provenance. Unassigned or ambiguous clinic records remain available for administrator review. The runbook explains how to rehearse migration from a fresh database, Gage's 0018 checkpoint, and the earlier JakesTest checkpoint on isolated data. [Migration paths](DATABASE.md#supported-migration-paths)
- FDA search uses the animal and veterinary adverse event endpoint for reported names and ingredients. The optional Green Book importer supplies official catalog entries and application numbers. Existing and manually entered medication records remain usable during an outage. New medication names default to Not reviewed. [openFDA endpoint documentation](https://open.fda.gov/apis/animalandveterinary/event/) · [FDA Green Book](https://animaldrugsatfda.fda.gov/adafda/)

## Decisions for Gage, Alice, and the sponsor

- Confirm clinic staff write permissions, provider enrollment and approval, and who may assign an unscoped legacy record to a clinic. Review approval timestamps set automatically by the original Gage role migration on databases that already applied it. Decide whether emergency cross-clinic access is needed and who can approve it.
- Confirm which visit, medication, and follow-up fields owners should see, especially for a pet that transfers between owners. Establish the process for linking an owner account and creating or ending shared ownership.
- Confirm visit status terminology and establish a classification policy and authorized reviewers before enabling assignment of new clinical attention labels.
- Define upload access, storage, and retention before enabling clinical attachments and pet photos. The current controls support local form review.
- Decide whether the current React release needs a vaccination workflow. The former Django vaccination table was removed in the historical 0003 migration. The integrated React pages contain visits, checkups, and procedures.
- Confirm how archived records can be restored, what audit events and retention are required, and which administrator roles can review them. Clinical rows record authors and timestamps. The audit-history page still needs an event service.
- Choose who owns deployment email, backup scheduling, and restore validation. Test a restore against the deployment settings before accepting the recovery procedure.

## Verification

Native PostgreSQL, browser, and role-isolation checks passed. [Testing results](TESTING_RESULTS.md)
