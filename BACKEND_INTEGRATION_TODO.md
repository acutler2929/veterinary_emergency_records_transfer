# VERT integration handoff

`JakesTest` connects the React workflow to PostgreSQL through the session and record APIs. The operational contracts are in [API.md](API.md), with local setup in [readme.md](readme.md) and the database runbook in [DATABASE.md](DATABASE.md).

## Defaults in this branch

- Approved veterinarians and clinic staff can read and maintain records scoped to their active clinic. Approved administrators have global record access. Approved owner accounts can read their linked owner profile and the records of pets they actively own. New and unapproved accounts have no record access.
- Archiving keeps database rows and removes them from normal views. Reassign or archive an owner's active pets before archiving the owner. Remove a visit's association from its medications or archive them before archiving the visit.
- FDA search uses the animal and veterinary adverse event endpoint for reported names and ingredients. The optional Green Book importer can supply official catalog entries and application numbers. Existing and manually entered prescriptions remain usable during an outage. New medication names default to `Not reviewed`. [openFDA endpoint documentation](https://open.fda.gov/apis/animalandveterinary/event/) · [FDA Green Book](https://animaldrugsatfda.fda.gov/adafda/)

## Decisions for Gage, Alice, and the sponsor

- Confirm clinical staff write permissions, provider enrollment and approval, and the process for assigning legacy owners and pets to clinics. Decide whether there should be emergency access across clinics and who approves it.
- Confirm the terminology for visit status and clinical attention. Define an approved classification policy and authorized reviewers before enabling assignment of new attention labels.
- Confirm which medication, visit, and follow-up fields pet owners should see and the workflow for linking owner accounts to records.
- Decide the media storage and retention policy before enabling uploads. The current photograph and note attachment controls allow local form review. No upload endpoint is active.
- Confirm whether vaccination records from the retired Django pages belong in the current React release. The former vaccination table was removed by the historical `0003` migration. The integrated React pages have no vaccination workflow.
- Confirm archival retention and restoration, audit-event storage and access, deployment email and account recovery, database backups, and restore validation. Updated-by and timestamp columns are available on clinical rows. The audit-history page remains pending an event service.
