import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import useResource from '../hooks/useResource';
import { integrated } from '../services/api';
import {
  Card,
  Field,
  Notice,
  PageHeading,
  RecordLink,
  ResourceState,
} from '../components/ui';
import { formDefinitions } from './fields';
import { normalizeValues, validate } from '../utils/validation';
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
  const [catalogId, setCatalogId] = useState(null);
  const [errors, setErrors] = useState({});
  const [message, setMessage] = useState('');
  const [valid, setValid] = useState(false);
  const [saving, setSaving] = useState(false);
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
      setCatalogId(null);
    }
  }, [resource.data, definition.fields]);
  const allowed =
    publicForm ||
    (id
      ? resource.data?.permissions?.update === true
      : auth?.permissions?.[`${definition.capability}_create`] === true);
  const canSave =
    integrated[definition.capability] &&
    allowed &&
    !preview &&
    (!id || Boolean(resource.data)) &&
    !options.loading &&
    !options.error;
  const needsOwnerClinic = !id && !preview && auth?.permissions?.clinics_edit === true &&
    (options.data?.clinics?.length ?? 0) > 1;
  const visibleFields = definition.fields.filter((field) => {
    if (kind === 'owner' && field.name === 'clinic_id') return needsOwnerClinic;
    return !field.when || field.when(values);
  });
  function fieldOptions(field) {
    let choices = field.options || options.data?.[field.source] || [];
    if (field.source === 'visits' && values.pet_id) {
      choices = choices.filter((item) => !item.pet_id || String(item.pet_id) === String(values.pet_id));
    }
    if (field.source === 'clinicians' && values.clinic_id) {
      choices = choices.filter((item) => !item.clinic_id || String(item.clinic_id) === String(values.clinic_id));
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
      if (kind === 'visit' && name === 'clinic_id' && value !== current.clinic_id) next.clinician_id = '';
      if (kind === 'pet' && name === 'microchip_id' && value.trim()) next.microchip_status = 'yes';
      for (const field of definition.fields) {
        if (field.type === 'checkbox' && field.when && !field.when(next))
          next[field.name] = false;
      }
      return next;
    });
    setErrors((current) => ({ ...current, [name]: '' }));
    setMessage('');
    setValid(false);
  }
  function check() {
    const nextErrors = validate(visibleFields, values);
    if (kind === 'owner' && needsOwnerClinic && !values.clinic_id) nextErrors.clinic_id = 'Choose the clinic responsible for this owner.';
    if (kind === 'visit' && !preview && !values.reason?.trim() && !values.presenting_concern?.trim()) nextErrors.reason = 'Enter a visit reason or presenting concern.';
    if (kind === 'pet' && values.is_birth_date_estimated && !values.date_of_birth) nextErrors.is_birth_date_estimated = 'Enter the estimated birth date.';
    for (const field of visibleFields) {
      const choices = field.options || options.data?.[field.source];
      if (
        field.type === 'select' &&
        values[field.name] &&
        choices &&
        !choices.some(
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
    if (!check()) return;
    if (!canSave) {
      setMessage(
        'Nothing was saved. Backend integration or permission is required.',
      );
      return;
    }
    setSaving(true);
    try {
      const payload = normalizeValues(values, visibleFields);
      if (resource.data?.updated_at) payload.updated_at = resource.data.updated_at;
      if (kind === 'pet') {
        delete payload.photo;
        if ('adopted' in payload && values.adopted == null) payload.adopted = null;
      }
      if (kind === 'medication' && catalogId) payload.catalog_id = catalogId;
      if (kind === 'visit') {
        if (!payload.entry_type) delete payload.entry_type;
        if (!payload.reason) delete payload.reason;
      }
      if (kind === 'reset') payload.token = query.get('token');
      const result = await api[definition.saver](payload, id);
      if (publicForm) {
        if (result.confirmed !== true)
          throw new Error('Django did not confirm this operation.');
        setMessage(
          kind === 'recovery'
            ? 'If this account is eligible, check your email for a reset link.'
            : 'Django confirmed the request. You can return to sign in.',
        );
      } else {
        if (!result.id)
          throw new Error(
            'The backend did not return a saved record. No save was confirmed.',
          );
        navigate(`${prefix}${definition.detailPath}${result.id}`, {
          state: { saved: true },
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
    } finally {
      setSaving(false);
    }
  }
  const heading = publicForm
    ? definition.title
    : `${id ? 'Edit' : 'Create'} ${definition.title}`;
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
      {kind === 'registration' && (
        <p className="muted">
          For veterinary providers and approved clinic staff.
        </p>
      )}
      {kind === 'owner' && resource.data?.name &&
        !resource.data.first_name && !resource.data.last_name && (
          <Notice>
            Existing owner name: {resource.data.name}. Enter first and last
            names separately; the existing full name has not been split.
          </Notice>
        )}
      {kind === 'reset' && (
        <Notice danger>
          {query.get('token')
            ? 'Reset link validity and expiration cannot be verified until the Django reset integration is connected.'
            : 'This reset link is missing its token. Open the full link from your recovery email.'}
        </Notice>
      )}
      {!publicForm && <ResourceState resource={resource} />}
      <ResourceState resource={options} />
      {!publicForm && !allowed && integrated[definition.capability] && (
        <Notice>You do not have permission to save this record.</Notice>
      )}
      <Card>
        <form noValidate onSubmit={submit}>
          {Object.values(errors).some(Boolean) && (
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
          {message && (
            <Notice
              danger={
                !publicForm ||
                (!message.startsWith('If this') &&
                  !message.startsWith('Django confirmed'))
              }
            >
              {message}
            </Notice>
          )}
          {valid && (
            <p role="status" className="validation-success">
              Inputs passed the frontend checks. Nothing has been saved.
            </p>
          )}
          <div className="form-grid">
            {visibleFields.map((field) => (
              <Field
                key={`${id ?? ''}:${field.name}`}
                field={{
                  ...field,
                  disabled:
                    (field.source && !options.data?.[field.source]?.length) ||
                    (!preview && id && (
                      (kind === 'visit' && ['pet_id', 'clinic_id'].includes(field.name)) ||
                      (kind === 'medication' && field.name === 'pet_id')
                    )),
                }}
                value={values[field.name]}
                error={errors[field.name]}
                onChange={update}
                options={fieldOptions(field)}
                recordedAttention={resource.data?.name === values.name ? resource.data?.clinical_attention : null}
              />
            ))}
          </div>
          <div className="form-actions">
            <button type="button" className="button secondary" onClick={check}>
              Check form
            </button>
            <button
              type="submit"
              className="button"
              disabled={
                !canSave || saving || (kind === 'reset' && !query.get('token'))
              }
            >
              {saving
                ? 'Saving…'
                : publicForm
                  ? kind === 'recovery'
                    ? 'Send reset link'
                    : kind === 'reset'
                      ? 'Reset password'
                      : 'Register'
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
