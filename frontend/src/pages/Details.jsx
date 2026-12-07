import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { ownerLabel, petLabel, petOwner } from '../utils/labels';
import { isDog } from '../utils/validation';
import { useAuth } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import useResource from '../hooks/useResource';
import {
  Card,
  DateValue,
  EmptyState,
  Icon,
  Notice,
  PageHeading,
  RecordLink,
  ResourceState,
  Value,
} from '../components/ui';

function SavedNotice() {
  const location = useLocation();
  if (location.state?.archiveMessage)
    return <Notice>{location.state.archiveMessage}</Notice>;
  if (location.state?.saved && location.state.photoError)
    return (
      <Notice danger>
        The pet was saved, but the photo was not: {location.state.photoError} Try again with Add photo.
      </Notice>
    );
  return location.state?.saved ? (
    <Notice>The backend confirmed this record was saved.</Notice>
  ) : null;
}

// Keep media same-origin and reject protocol-relative or backslash URLs.
function safePhotoUrl(url) {
  return typeof url === 'string' && url.startsWith('/') && !url.startsWith('//') && !/[\\\s]/.test(url)
    ? url
    : null;
}

// The photo at full size over the page. Escape, Close or a click outside the photo closes it.
function PhotoViewer({ url, name, onClose }) {
  const closeButton = useRef(null);
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const opener = document.activeElement;
    closeButton.current?.focus();
    function onKey(event) {
      if (event.key === 'Escape') close.current();
      if (event.key === 'Tab') {
        event.preventDefault(); // keep focus inside the viewer; Close is its only control
        closeButton.current?.focus();
      }
    }
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      opener?.focus?.();
    };
  }, []);
  return (
    <div className="photo-viewer" role="dialog" aria-modal="true" aria-label={`${name}, enlarged photo`} onClick={onClose}>
      <img src={url} alt={`${name}, enlarged patient photograph`} onClick={(event) => event.stopPropagation()} />
      <button ref={closeButton} type="button" className="button secondary photo-viewer-close" onClick={onClose}>
        Close
      </button>
    </div>
  );
}

// The pet's photo, with Add / Change / Remove for vets, admins and the pet's owners
// Clicking the photo opens it enlarged.
function PetPhoto({ pet, onChanged }) {
  const { api } = useWorkspace();
  const input = useRef(null);
  const [failed, setFailed] = useState(null);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState('');
  const [enlarged, setEnlarged] = useState(false);
  const url = safePhotoUrl(pet.photo_url);
  const canChange = pet.can_change_photo === true && Boolean(api.uploadPetPhoto);

  async function run(action) {
    setBusy(true);
    setError('');
    setConfirming(false);
    try {
      await action();
      onChanged();
    } catch (problem) {
      setError(problem.errors?.photo?.[0]?.message || problem.message);
    } finally {
      setBusy(false);
    }
  }
  function choose(event) {
    const file = event.target.files[0];
    event.target.value = '';
    if (file) run(() => api.uploadPetPhoto(pet.id, file));
  }
  return (
    <div className="pet-photo-column">
      <div className="pet-photo">
        {url && failed !== url ? (
          <button type="button" className="pet-photo-open" title="Click to enlarge" onClick={() => setEnlarged(true)}>
            <img src={url} alt={`${pet.name}, patient photograph`} onError={() => setFailed(url)} />
            <span className="sr-only"> (open larger)</span>
          </button>
        ) : (
          <span role="img" aria-label="Pet photograph unavailable">
            <Icon name="paw" size={48} />
          </span>
        )}
      </div>
      {canChange && (
        <div className="pet-photo-actions">
          <input
            ref={input}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            className="sr-only"
            tabIndex={-1}
            aria-label={`Choose a photo of ${pet.name}`}
            onChange={choose}
          />
          {confirming ? (
            <>
              <span>Remove photo?</span>
              <button type="button" className="text-link toggle-link" onClick={() => run(() => api.removePetPhoto(pet.id))}>
                Yes
              </button>
              <button type="button" className="text-link toggle-link" onClick={() => setConfirming(false)}>
                No
              </button>
            </>
          ) : (
            <>
              <button type="button" className="text-link toggle-link" disabled={busy} onClick={() => input.current?.click()}>
                {busy ? 'Saving…' : url ? 'Change photo' : 'Add photo'}
              </button>
              {url && !busy && (
                <button type="button" className="text-link toggle-link" onClick={() => setConfirming(true)}>
                  Remove
                </button>
              )}
            </>
          )}
        </div>
      )}
      {error && <p className="field-error" role="alert">{error}</p>}
      {enlarged && <PhotoViewer url={url} name={pet.name} onClose={() => setEnlarged(false)} />}
    </div>
  );
}

function ArchiveAction({ record, label, archive, returnTo }) {
  const navigate = useNavigate();
  const { preview, prefix } = useWorkspace();
  const [confirming, setConfirming] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  if (preview || !record?.permissions?.archive) return null;

  async function submit() {
    setSaving(true);
    setError('');
    try {
      const result = await archive(record.id, record.updated_at);
      if (result.id !== record.id || !result.archived_at)
        throw new Error('Django did not confirm the archive.');
      navigate(`${prefix}${returnTo}`, {
        replace: true,
        state: { archiveMessage: `The ${label} was archived.` },
      });
    } catch (failure) {
      setError(failure.message);
    } finally {
      setSaving(false);
    }
  }
  return (
    <div>
      {confirming ? (
        <>
          <button type="button" className="button secondary" disabled={saving} onClick={submit}>
            {saving ? 'Archiving…' : 'Confirm archive'}
          </button>
          <button type="button" className="button secondary" disabled={saving} onClick={() => {
            setConfirming(false);
            setError('');
          }}>
            Cancel
          </button>
        </>
      ) : (
        <button type="button" className="button secondary" onClick={() => setConfirming(true)}>
          Archive {label}
        </button>
      )}
      {error && <Notice danger>{error}</Notice>}
    </div>
  );
}

function Facts({ entries }) {
  return (
    <dl className="facts">
      {entries.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>
            <Value>{value}</Value>
          </dd>
        </div>
      ))}
    </dl>
  );
}
export function OwnerDetail() {
  const { id } = useParams();
  const { api, can, preview } = useWorkspace();
  const resource = useResource(api.owner, id);
  const owner = resource.data;
  const auth = useAuth();
  // A pet owner looking at their own account (the "My account" menu item).
  const ownAccount = !preview && owner && String(auth?.user?.owner_id) === String(owner.id);
  return (
    <>
      <PageHeading
        title={owner ? ownerLabel(owner) : 'Owner profile'}
        description={`Owner ID: ${id}`}
      >
        {owner && (preview || owner.permissions?.update) && (
          <RecordLink className="button secondary" to={`/owners/${id}/edit`}>
            {ownAccount ? 'Edit my details' : 'Edit owner'}
          </RecordLink>
        )}
        {owner && can('pets_create') && (
          <RecordLink className="button" to={`/pets/new?owner_id=${id}`}>
            <Icon name="plus" />
            Add pet
          </RecordLink>
        )}
        <ArchiveAction key={id} record={owner} label="owner" archive={api.archiveOwner} returnTo="/owners" />
      </PageHeading>
      <SavedNotice />
      <ResourceState resource={resource} />
      {owner && <div className="detail-grid">
        <Card title="Contact information">
          <Facts
            entries={[
              ['Email', owner?.email],
              ['Phone', owner?.phone],
              ['Address', owner?.address],
              ['Emergency contact', owner?.emergency_contact_name],
              ['Emergency phone', owner?.emergency_contact_phone],
            ]}
          />
          <p className="clinical-text">
            <Value>{owner?.notes}</Value>
          </p>
        </Card>
        <Card title="Associated pets">
          {owner?.pets?.length ? (
            owner.pets.map((pet) => (
              <RecordLink
                className="patient-row"
                key={pet.id}
                to={`/pets/${pet.id}`}
              >
                <span className="patient-avatar">
                  <Icon name="paw" />
                </span>
                <div>
                  <strong>{petLabel(pet, owner)}</strong>
                  <p>
                    {pet.species_label || pet.species} · {pet.breed || 'Breed not recorded'}
                  </p>
                </div>
                <Icon name="arrow" size={18} />
              </RecordLink>
            ))
          ) : (
            <EmptyState title="No associated pets">
              No active pets are associated with this owner.
            </EmptyState>
          )}
        </Card>
      </div>}
    </>
  );
}
export function ClinicDetail() {
  const { id } = useParams();
  const { api, preview } = useWorkspace();
  const resource = useResource(api.clinic, id);
  const clinic = resource.data;
  return (
    <>
      <PageHeading
        title={clinic?.name || 'Clinic information'}
        description={`Clinic ID: ${id}`}
      >
        {clinic && (preview || clinic.permissions?.update) && (
          <RecordLink to={`/clinics/${id}/edit`} className="button secondary">Edit clinic</RecordLink>
        )}
      </PageHeading>
      <SavedNotice />
      <ResourceState resource={resource} />
      {clinic && !clinic.permissions?.update && (
        <Notice>
          Clinic information is read-only. Edit access has not been granted.
        </Notice>
      )}
      {clinic && <Card title="Clinic contact details">
        <Facts
          entries={[
            ['Clinic identifier', id],
            ['Name', clinic?.name],
            ['Address', clinic?.address],
            ['Phone', clinic?.phone],
          ]}
        />
      </Card>}
    </>
  );
}

export function MedicalFinding({ title, finding, recordingLabel, children }) {
  let stateLabel = 'Not recorded';
  if (finding?.state === 'absent') stateLabel = 'Confirmed absence';
  if (finding?.state === 'recorded')
    stateLabel = finding.text || 'Recorded — see entries';
  return (
    <section
      className={`critical-item ${finding?.state === 'recorded' ? 'recorded' : ''}`}
    >
      <h3>{title}</h3>
      <p>{recordingLabel}{stateLabel}</p>
      {children}
    </section>
  );
}

const VISITS_SHOWN = 3;

// Active medications first; within each group, earliest start date first. No start date goes last.
function medicationOrder(a, b) {
  if ((a.active === true) !== (b.active === true)) return a.active === true ? -1 : 1;
  if (a.started_on !== b.started_on) {
    if (!a.started_on) return 1;
    if (!b.started_on) return -1;
    return a.started_on < b.started_on ? -1 : 1;
  }
  return a.id - b.id;
}

export function PetDetail() {
  const { id } = useParams();
  const { api, can, preview } = useWorkspace();
  const resource = useResource(api.pet, id);
  const pet = resource.data;
  // Holds the pet ID whose full visit list is open, so it closes again on another pet's page.
  const [allVisitsFor, setAllVisitsFor] = useState(null);
  // Same idea for inactive medications: hidden until opened, and closed again on another pet's page.
  const [inactiveMedsFor, setInactiveMedsFor] = useState(null);
  const activeMedications =
    pet?.medications?.filter((item) => item.active === true) || [];
  const medicationFinding = activeMedications.length
    ? { state: 'recorded', text: pet?.critical?.medications?.text }
    : pet?.critical?.medications;
  const recentProcedures = (pet?.visits || [])
    .filter((visit) => visit.entry_type === 'procedure' && visit.status === 'completed')
    .slice(0, 5);
  // Visits stay at the pet's own clinic, so another clinic's patient gets no Create visit button.
  const canCreateVisit = pet && can('visits_create') && pet.can_add_visit !== false;
  // Visits arrive newest first: show the 3 newest and keep the rest behind the toggle.
  const visits = pet?.visits || [];
  const showAllVisits = allVisitsFor === id;
  const shownVisits = showAllVisits ? visits : visits.slice(0, VISITS_SHOWN);
  const hiddenVisitCount = visits.length - VISITS_SHOWN;
  const canAddMedication = pet && can('medications_create');
  const medications = [...(pet?.medications || [])].sort(medicationOrder);
  const inactiveCount = medications.filter((med) => med.active !== true).length;
  const showInactive = inactiveMedsFor === id;
  const shownMedications = showInactive ? medications : medications.filter((med) => med.active === true);
  return (
    <>
      <PageHeading
        eyebrow="Patient medical record"
        title={pet ? petLabel(pet) : 'Pet medical record'}
        description={`Patient ID: ${id}`}
      >
        {pet && (preview || pet.permissions?.update) && (
          <RecordLink to={`/pets/${id}/edit`} className="button secondary">Edit pet</RecordLink>
        )}
        {canCreateVisit && (
          <RecordLink to={`/visits/new?pet_id=${id}`} className="button">
            <Icon name="plus" />
            Create visit
          </RecordLink>
        )}
        <ArchiveAction key={id} record={pet} label="pet" archive={api.archivePet} returnTo="/pets" />
      </PageHeading>
      <SavedNotice />
      <ResourceState resource={resource} />
      {pet && <>
      <section className="patient-summary">
        <PetPhoto key={`${pet.id}-${pet.photo_url}`} pet={pet} onChanged={resource.retry} />
        <div>
          <h2>{pet ? petLabel(pet) : 'Patient information unavailable'}</h2>
          <p>
            <Value>{pet.species_label || pet.species}</Value> · <Value>{pet.breed}</Value>
          </p>
          {pet?.owner_id && (
            <RecordLink to={`/owners/${pet.owner_id}`} className="text-link">
              Owner: {ownerLabel(petOwner(pet))}{' '}
              <Icon name="arrow" size={16} />
            </RecordLink>
          )}
        </div>
        <div className="summary-facts">
          <span>
            Weight
            <strong>
              {pet?.weight_lbs === undefined || pet?.weight_lbs === null
                ? 'Not recorded'
                : `${pet.weight_lbs} lb`}
            </strong>
          </span>
          <span>
            Date of birth
            <strong>
              <DateValue value={pet.date_of_birth} />
              {pet.is_birth_date_estimated && ' (estimated)'}
            </strong>
          </span>
        </div>
      </section>
      <Card
        className="critical-card"
        title={
          <>
            <Icon name="alert" />
            Critical Medical Information
          </>
        }
      >
        <p className="critical-intro">
          Recorded findings are shown below. “Not recorded” does not confirm the
          absence of a condition.
        </p>
        <div className="critical-grid">
          <MedicalFinding
            title="Allergies"
            finding={pet?.critical?.allergies}
          />
          <MedicalFinding
            title="Active medications"
            finding={medicationFinding}
          >
            {activeMedications.map((item) => (
              <RecordLink
                key={item.id}
                to={`/medications/${item.id}`}
                className="critical-entry"
              >
                <strong>{item.name}</strong>
                <small>{item.directions}</small>
              </RecordLink>
            ))}
          </MedicalFinding>
          <MedicalFinding
            title="Chronic conditions"
            finding={pet?.critical?.chronic_conditions}
          />
          <MedicalFinding
            title="Recent major procedures"
            finding={pet?.critical?.procedures}
            recordingLabel={recentProcedures.length > 0 ? 'Manual recording: ' : ''}
          >
            {recentProcedures.length > 0 && <p>Completed procedure visits</p>}
            {recentProcedures.map((visit) => (
              <RecordLink key={visit.id} to={`/visits/${visit.id}`} className="critical-entry">
                <strong>{visit.reason || visit.presenting_concern || 'Procedure'}</strong>
                {' · '}<DateValue value={visit.occurred_at} />
              </RecordLink>
            ))}
          </MedicalFinding>
        </div>
      </Card>
      {/* Row 1: compact patient facts beside the notes. Row 2: visits beside medications. */}
      <div className="pet-info-row">
          <Card title="Patient information" className="pet-info-card">
            <Facts
              entries={[
                ['Species', pet.species_label || pet.species],
                ...(isDog(pet?.species)
                  ? [[
                      'Adopted',
                      typeof pet.adopted === 'boolean'
                        ? pet.adopted ? 'Yes' : 'No'
                        : null,
                    ]]
                  : []),
                ['Breed', pet?.breed],
                ['Sex', pet.sex_label || pet.sex],
                ['Reproductive status', pet.reproductive_status_label || pet.reproductive_status],
                ['Age when date is unknown', pet?.age],
                ['Color / markings', pet?.color_markings],
                ['Microchip status', { yes: 'Yes', no: 'No', unknown: 'Unknown' }[pet.microchip_status]],
                ['Microchip ID', pet?.microchip_id],
              ]}
            />
          </Card>
          <Card title="Medical notes">
            <p className="clinical-text">
              <Value>{pet?.notes}</Value>
            </p>
          </Card>
      </div>
      <div className="detail-grid pet-records-grid">
          <Card
            title="Visit history"
            action={
              <div className="card-actions">
                {hiddenVisitCount > 0 && (
                  <button
                    type="button"
                    className="text-link toggle-link"
                    aria-expanded={showAllVisits}
                    onClick={() => setAllVisitsFor(showAllVisits ? null : id)}
                  >
                    {showAllVisits ? 'Show fewer visits' : `Show all ${visits.length} visits`}
                    <span className="toggle-arrow" aria-hidden="true">▾</span>
                  </button>
                )}
                {canCreateVisit && <RecordLink to={`/visits/new?pet_id=${id}`} className="text-link">
                  Create visit
                </RecordLink>}
              </div>
            }
          >
            {visits.length ? (
              shownVisits.map((visit) => (
                <RecordLink
                  to={`/visits/${visit.id}`}
                  key={visit.id}
                  className="visit-card"
                >
                  <span className="badge">
                    <Value>{visit.status_label || visit.status}</Value>
                  </span>
                  <h3>
                    <DateValue value={visit.occurred_at} />
                  </h3>
                  <p>
                    <Value>{visit.presenting_concern || visit.reason}</Value>
                  </p>
                  <small>
                    <Value>{visit.clinician_name}</Value>
                  </small>
                </RecordLink>
              ))
            ) : (
              <EmptyState title="No visits recorded">
                Recorded visits will appear here.
              </EmptyState>
            )}
          </Card>
          <Card
            title="Medication entries"
            action={
              <div className="card-actions">
                {inactiveCount > 0 && (
                  <button
                    type="button"
                    className="text-link toggle-link"
                    aria-expanded={showInactive}
                    onClick={() => setInactiveMedsFor(showInactive ? null : id)}
                  >
                    {showInactive ? 'Hide inactive' : `Show ${inactiveCount} inactive`}
                    <span className="toggle-arrow" aria-hidden="true">▾</span>
                  </button>
                )}
                {canAddMedication && <RecordLink
                  to={`/medications/new?pet_id=${id}`}
                  className="text-link"
                >
                  Add medication
                </RecordLink>}
              </div>
            }
          >
            {medications.length > 0 && shownMedications.length === 0 && (
              <p className="muted">No active medications. Open the inactive list to see past medications.</p>
            )}
            {medications.length ? (
              shownMedications.map((med) => (
                <RecordLink
                  to={`/medications/${med.id}`}
                  key={med.id}
                  className="list-row"
                >
                  <div>
                    <strong>{med.name}</strong>
                    <small>{med.directions}</small>
                  </div>
                  <span className="badge">{med.status_label || med.status || 'Not recorded'}</span>
                </RecordLink>
              ))
            ) : (
              <EmptyState title="No medication entries recorded">
                Check recorded findings before relying on medication history.
              </EmptyState>
            )}
          </Card>
      </div>
      </>}
    </>
  );
}
export function VisitDetail() {
  const { id } = useParams();
  const { api, can, preview } = useWorkspace();
  const resource = useResource(api.visit, id);
  const visit = resource.data;
  return (
    <>
      <PageHeading title="Visit documentation" description={`Visit ID: ${id}`}>
        {visit && (preview || visit.permissions?.update) && (
          <RecordLink to={`/visits/${id}/edit`} className="button secondary">Edit documentation</RecordLink>
        )}
        {visit && can('medications_create') && (
          <RecordLink
            to={`/medications/new?visit_id=${id}${visit.pet_id ? `&pet_id=${visit.pet_id}` : ''}`}
            className="button"
          >
            <Icon name="plus" />
            Add medication
          </RecordLink>
        )}
        <ArchiveAction key={id} record={visit} label="visit" archive={api.archiveVisit} returnTo="/visits" />
      </PageHeading>
      <SavedNotice />
      <ResourceState resource={resource} />
      {visit && <>
      <Card title="Encounter">
        <Facts
          entries={[
            [
              'Pet',
              visit?.pet_id ? (
                <RecordLink to={`/pets/${visit.pet_id}`}>
                  {visit.pet_name || visit.pet_id}
                </RecordLink>
              ) : null,
            ],
            ['Clinic', visit?.clinic_name],
            ['Clinician', visit?.clinician_name],
            ['Encounter type', visit.entry_type_label || visit.entry_type],
            ['Reason', visit.reason],
            [
              'Date and time',
              <DateValue key="date" value={visit?.occurred_at} />,
            ],
            ['Status', visit.status_label || visit.status],
            ['Author', visit?.author],
            [
              'Last updated',
              <DateValue key="updated" value={visit?.updated_at} />,
            ],
          ]}
        />
      </Card>
      <div className="documentation-grid">
        {[
          ['presenting_concern', 'Presenting concern'],
          ['examination_findings', 'Examination findings'],
          ['diagnostic_results', 'Diagnostic results'],
          ['assessment', 'Assessment / diagnosis'],
          ['treatment', 'Treatment'],
          ['follow_up', 'Follow-up recommendations'],
          ['notes', 'Additional clinical notes'],
        ].map(([key, title]) => (
          <Card title={title} key={key}>
            <p className="clinical-text">
              <Value>{visit?.[key]}</Value>
            </p>
          </Card>
        ))}
      </div>
      {visit.medications?.length > 0 && (
        <Card title="Associated medications">
          {visit.medications.map((medication) => (
            <RecordLink key={medication.id} to={`/medications/${medication.id}`} className="list-row">
              <strong>{medication.name}</strong>
              <span className="badge">{medication.status_label || medication.status}</span>
            </RecordLink>
          ))}
        </Card>
      )}
      </>}
    </>
  );
}
export function MedicationDetail() {
  const { id } = useParams();
  const { api, preview } = useWorkspace();
  const resource = useResource(api.medication, id);
  const medication = resource.data;
  return (
    <>
      <PageHeading
        title={medication?.name || 'Medication entry'}
        description={`Medication ID: ${id}`}
      >
        {medication && (preview || medication.permissions?.update) && (
          <RecordLink to={`/medications/${id}/edit`} className="button secondary">Edit medication</RecordLink>
        )}
        <ArchiveAction
          key={id}
          record={medication}
          label="medication"
          archive={api.archiveMedication}
          returnTo={medication?.pet_id ? `/pets/${medication.pet_id}` : '/pets'}
        />
      </PageHeading>
      <SavedNotice />
      <ResourceState resource={resource} />
      {medication && <Card title="Medication details">
        <Facts
          entries={[
            ['Name', medication?.name],
            ['Status', medication.status_label || medication.status],
            ['Clinical attention', medication.clinical_attention_label || 'Not reviewed'],
            ...(medication.catalog_source ? [
              ['Catalog source', { openfda: 'openFDA', green_book: 'FDA Green Book' }[medication.catalog_source] || medication.catalog_source],
              ['Active ingredient', medication.active_ingredient],
              ['FDA application number', medication.fda_application_number],
            ] : []),
            ...(medication.started_on ? [['Start date', <DateValue key="start" value={medication.started_on} />]] : []),
            ...(medication.ended_on ? [['End date', <DateValue key="end" value={medication.ended_on} />]] : []),
            [
              'Pet',
              medication?.pet_id ? (
                <RecordLink to={`/pets/${medication.pet_id}`}>
                  Open pet record
                </RecordLink>
              ) : null,
            ],
            [
              'Associated visit',
              medication?.visit_id ? (
                <RecordLink to={`/visits/${medication.visit_id}`}>
                  Open visit
                </RecordLink>
              ) : null,
            ],
          ]}
        />
        <h3>Dosage / directions</h3>
        <p className="clinical-text">
          <Value>{medication?.directions}</Value>
        </p>
      </Card>}
    </>
  );
}
