import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import useResource from '../hooks/useResource';
import { authApi, integrated } from '../services/api';
import {
  Card,
  Field,
  Notice,
  PageHeading,
  RecordLink,
  ResourceState,
} from '../components/ui';
import { formDefinitions } from './fields';
import { normalizeValues, validReproductiveStatus, validate } from '../utils/validation';
import { ownerLabel, petLabel } from '../utils/labels';

const noRecord = async () => null;
const noOptions = async () => ({});

export function initialValues(definition, query) {
  const values = {};
  for (const field of definition.fields)
    values[field.name] = field.type === 'checkbox'
      ? field.defaultValue === true
      : field.defaultValue ?? '';
  for (const name of ['owner_id', 'pet_id', 'visit_id']) {
    if (query.get(name) && name in values) values[name] = query.get(name);
  }
  return values;
}
export function editValues(data, fields) {
  const values = {};
  for (const field of fields)
    values[field.name] = field.type === 'checkbox'
      ? (field.name === 'adopted' ? data[field.name] ?? null : data[field.name] === true)
      : data[field.name] ?? field.defaultValue ?? '';
  for (const field of fields) {
    if (field.type === 'checkbox' && field.when && !field.when(values))
      values[field.name] = false;
  }
  for (const key of ['allergies', 'chronic_conditions', 'procedures']) {
    if (data.critical?.[key]) {
      values[`${key}_state`] = data.critical[key].state;
      values[key] = data.critical[key].text || '';
    }
  }
  if (data.occurred_at) {
    const date = new Date(data.occurred_at);
    if (!Number.isNaN(date.getTime())) {
      const local = new Date(date.getTime() - date.getTimezoneOffset() * 60000);
      values.occurred_at = local.toISOString().slice(0, 16);
    }
  }
  return values;
}

export default function RecordForm({ kind, publicForm = false }) {
  const definition = formDefinitions[kind];
  const { id } = useParams();
  const [query] = useSearchParams();
  const { api, preview, prefix } = useWorkspace();
  const auth = useAuth();
  const navigate = useNavigate();
  const [values, setValues] = useState(() => initialValues(definition, query));
  const [draftRecord, setDraftRecord] = useState(null);
  const [catalogId, setCatalogId] = useState(null);
  const [errors, setErrors] = useState({});
  const [message, setMessage] = useState('');
  const [valid, setValid] = useState(false);
  const [saving, setSaving] = useState(false);
  const [registrationStatus, setRegistrationStatus] = useState('');
  const summary = useRef(null);
  const resource = useResource(
    id && definition.loader ? api[definition.loader] : noRecord,
    id,
  );
  const options = useResource(
    definition.fields.some((field) => field.source) ? api.options : noOptions,
  );
  useEffect(() => {
    if (resource.data) {
      setValues(editValues(resource.data, definition.fields));
      setDraftRecord(resource.data);
      setCatalogId(null);
      setErrors({});
      setMessage('');
      setValid(false);
    }
  }, [resource.data, definition.fields]);
  // Keep edit controls hidden until the current response has populated the draft.
  const draftReady = !id || Boolean(resource.data && draftRecord === resource.data);
  const creatingVisit = kind === 'visit' && !id;
  const visitAssignment = options.data?.visit_assignment;
  const chooseVisitClinic = Boolean(creatingVisit && visitAssignment && visitAssignment.clinic_id == null &&
    options.data.clinics?.length > 1);
  const hasVisitAssignment = visitAssignment?.clinic_id != null || chooseVisitClinic;
  // A new visit's clinician is chosen from the vets at the visit's clinic: the admin's pick, or the user's own clinic.
  const visitClinicId = creatingVisit
    ? (chooseVisitClinic ? values.clinic_id : visitAssignment?.clinic_id) || ''
    : '';
  const vetAtClinic = (vetId, clinicId) => (options.data?.clinicians || []).some(
    (vet) => String(vet.id) === String(vetId) && String(vet.clinic_id) === String(clinicId),
  );
  const ownVetId = vetAtClinic(visitAssignment?.clinician_id, visitClinicId)
    ? String(visitAssignment.clinician_id)
    : '';
  useEffect(() => {
    // A vet creating a visit at their own clinic starts with themselves chosen.
    if (ownVetId) setValues((current) => (current.clinician_id ? current : { ...current, clinician_id: ownVetId }));
  }, [ownVetId]);
  const allowed =
    publicForm ||
    (id
      ? resource.data?.permissions?.update === true
      : auth?.permissions?.[`${definition.capability}_create`] === true);
  const canSave =
    integrated[definition.capability] &&
    allowed &&
    !preview &&
    (!publicForm || !auth?.loading) &&
    (!creatingVisit || hasVisitAssignment) &&
    draftReady &&
    !options.loading &&
    !options.error;
  const needsOwnerClinic = !id && !preview && auth?.permissions?.clinics_edit === true &&
    (options.data?.clinics?.length ?? 0) > 1;
  const recordedStatus = kind === 'pet' && draftRecord?.reproductive_status;
  const historicalStatus = recordedStatus === values.reproductive_status &&
    values.sex === draftRecord?.sex && !validReproductiveStatus(values.sex, recordedStatus);
  // A pet owner editing their own account changes only their contact details; the notes are the clinic's.
  const selfService = !preview && auth?.user?.role === 'pet_owner';
  const visibleFields = definition.fields.filter((field) => {
    if (kind === 'owner' && field.name === 'clinic_id') return needsOwnerClinic;
    if (kind === 'owner' && field.name === 'notes' && selfService) return false;
    return !field.when || field.when(values);
  }).map((field) => {
    if (kind === 'visit' && (
      (field.name === 'clinic_id' && !chooseVisitClinic) ||
      (id && (field.name === 'clinician_id' || field.name === 'pet_id'))
    )) return { ...field, type: 'text', required: false, source: null, readOnly: true, hint: 'Read only' };
    if (kind === 'visit' && field.name === 'clinician_id' && !visitClinicId) {
      return { ...field, locked: true, placeholder: 'Pick a clinic first' };
    }
    if (field.name === 'reproductive_status' && historicalStatus) {
      return { ...field, recordedLabel: `${draftRecord.reproductive_status_label || recordedStatus} (historical value)` };
    }
    return field;
  });
  const editableFields = visibleFields.filter((field) => !field.readOnly);
  const visitLabels = {
    pet_id: resource.data?.pet_name,
    clinic_id: id ? resource.data?.clinic_name : visitAssignment?.clinic_name,
    clinician_id: id ? resource.data?.clinician_name : visitAssignment?.clinician_name,
  };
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
      ...current,
      [name]: '',
      ...(kind === 'pet' && name === 'sex' ? { reproductive_status: '' } : {}),
    }));
    setMessage('');
    setValid(false);
  }
  function check() {
    const nextErrors = validate(editableFields, values);
    if (kind === 'owner' && needsOwnerClinic && !values.clinic_id) nextErrors.clinic_id = 'Choose the clinic responsible for this owner.';
    if (kind === 'visit' && !preview && !values.reason?.trim() && !values.presenting_concern?.trim()) nextErrors.reason = 'Enter a visit reason or presenting concern.';
    if (kind === 'pet' && values.is_birth_date_estimated && !values.date_of_birth) nextErrors.is_birth_date_estimated = 'Enter the estimated birth date.';
    for (const field of editableFields) {
      if (field.name === 'reproductive_status' && historicalStatus) continue;
      const choices = field.options || options.data?.[field.source];
      if (
        (field.type === 'select' || field.type === 'pet') &&
        values[field.name] &&
        (field.type === 'pet' || choices) &&
        !fieldOptions(field).some(
          (item) =>
            String(item.value ?? item.id) === String(values[field.name]),
        )
      )
        nextErrors[field.name] = 'Select an authorized option.';
    }
    setErrors(nextErrors);
    const result = Object.keys(nextErrors).length === 0;
    setValid(result);
    setMessage('');
    if (!result) setTimeout(() => summary.current?.focus(), 0);
    return result;
  }
  async function submit(event) {
    event.preventDefault();
    if (!draftReady || saving) return;
    if (!check()) return;
    if (!canSave) {
      setMessage(
        'Nothing was saved. Backend integration or permission is required.',
      );
      return;
    }
    setSaving(true);
    setValid(false);
    try {
      const payload = normalizeValues(values, editableFields);
      if (resource.data?.updated_at) payload.updated_at = resource.data.updated_at;
      if (kind === 'pet') {
        delete payload.photo;
        if (historicalStatus) delete payload.reproductive_status;
        if ('adopted' in payload && values.adopted == null) payload.adopted = null;
      }
      if (kind === 'medication' && catalogId) payload.catalog_id = catalogId;
      if (kind === 'visit') {
        if (!payload.entry_type) delete payload.entry_type;
        if (!payload.reason) delete payload.reason;
      }
      if (publicForm) {
        const result = await authApi.register(payload);
        if (result.confirmed !== true || result.status !== 'pending')
          throw new Error('Django did not confirm this operation.');
        setValues(initialValues(definition, query));
        setRegistrationStatus(result.message || 'Eligible requests are reviewed before clinic access is granted.');
      } else {
        const result = await api[definition.saver](payload, id);
        if (!result.id)
          throw new Error(
            'The backend did not return a saved record. No save was confirmed.',
          );
        // The pet is saved first; a chosen photo is then uploaded on its own (ADR-0048).
        let photoError = '';
        if (kind === 'pet' && values.photo instanceof File && api.uploadPetPhoto) {
          try {
            await api.uploadPetPhoto(result.id, values.photo);
          } catch (error) {
            photoError = error.errors?.photo?.[0]?.message || error.message;
          }
        }
        navigate(`${prefix}${definition.detailPath}${result.id}`, {
          state: { saved: true, photoError },
        });
      }
    } catch (error) {
      setMessage(error.message);
      setValid(false);
      const fieldErrors = {};
      for (const [name, messages] of Object.entries(error.errors || {})) {
        fieldErrors[name] = Array.isArray(messages)
          ? messages.map((item) => item.message || item).join(' ')
          : String(messages);
      }
      setErrors(fieldErrors);
      if (Object.keys(fieldErrors).length) setTimeout(() => summary.current?.focus(), 0);
    } finally {
      setSaving(false);
    }
  }
  const heading = publicForm
    ? definition.title
    : kind === 'owner' && selfService
      ? 'Edit my account'
      : `${id ? 'Edit' : 'Create'} ${definition.title}`;
  if (registrationStatus) return <Notice>{registrationStatus}</Notice>;
  return (
    <>
      {!publicForm && (
        <PageHeading
          title={heading}
          description="Required fields are marked with an asterisk. Optional medical information can remain unrecorded."
        />
      )}
      {preview ? (
        <Notice>Sample preview is read-only. Check form validates your inputs.</Notice>
      ) : !integrated[definition.capability] && (
        <Notice>
          <strong>Backend integration pending.</strong>{' '}
          Saving{' '}
          {definition.title.toLowerCase()} is unavailable until its backend
          contract and permissions are ready. Check form validates your inputs
          only.
        </Notice>
      )}
      {kind === 'owner' && resource.data?.name &&
        !resource.data.first_name && !resource.data.last_name && (
          <Notice>
            Existing owner name: {resource.data.name}. Enter first and last
            names separately; the existing full name has not been split.
          </Notice>
        )}
      {!publicForm && <ResourceState resource={
        resource.data && !draftReady ? { ...resource, loading: true } : resource
      } />}
      <ResourceState resource={options} />
      {creatingVisit && !preview && allowed && options.data && !hasVisitAssignment && (
        <Notice>Visit creation requires an approved, active clinic assignment.</Notice>
      )}
      {!publicForm && draftReady && !allowed && integrated[definition.capability] && (
        <Notice>You do not have permission to save this record.</Notice>
      )}
      <Card>
        <form noValidate onSubmit={submit}>
          {draftReady && Object.values(errors).some(Boolean) && (
            <div
              role="alert"
              className="error-summary"
              tabIndex={-1}
              ref={summary}
            >
              Please correct the highlighted fields. Your other entries are
              still here.
            </div>
          )}
          {draftReady && message && <Notice danger>{message}</Notice>}
          {draftReady && valid && (
            <p role="status" className="validation-success">
              Inputs passed the frontend checks. Nothing has been saved.
            </p>
          )}
          {draftReady && <div className="form-grid">
            {visibleFields.map((field) => (
              <Field
                key={`${id ?? ''}:${field.name}`}
                field={{
                  ...field,
                  disabled:
                    field.locked ||
                    (field.source && (field.type === 'pet'
                      ? options.loading || Boolean(options.error)
                      : !options.data?.[field.source]?.length)) ||
                    (!preview && id && kind === 'medication' && field.name === 'pet_id'),
                }}
                value={field.readOnly ? visitLabels[field.name] : values[field.name]}
                error={errors[field.name]}
                onChange={update}
                options={fieldOptions(field)}
                recordedAttention={resource.data?.name === values.name ? resource.data?.clinical_attention : null}
              />
            ))}
          </div>}
          <div className="form-actions">
            <button type="button" className="button secondary" onClick={check} disabled={!draftReady}>
              Check form
            </button>
            <button
              type="submit"
              className="button"
              disabled={!canSave || saving}
            >
              {saving
                ? 'Saving…'
                : publicForm
                  ? 'Register'
                  : 'Save record'}
            </button>
            {!publicForm && (
              <RecordLink
                to={id ? `${definition.detailPath}${id}` : '/'}
                className="text-link"
              >
                Cancel
              </RecordLink>
            )}
          </div>
        </form>
      </Card>
    </>
  );
}
