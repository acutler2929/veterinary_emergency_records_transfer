export class ApiError extends Error {
  constructor(message, status, errors = {}) {
    super(message);
    this.status = status;
    this.errors = errors;
  }
}

let csrfToken = '';

// uses the Django session cookie; no credentials or records go into browser storage
export async function request(path, options = {}) {
  const headers = { Accept: 'application/json', ...options.headers };
  if (options.body) headers['Content-Type'] = 'application/json';
  if (options.method && options.method !== 'GET')
    headers['X-CSRFToken'] = csrfToken;
  let response;
  try {
    response = await fetch(path, {
      ...options,
      headers,
      credentials: 'same-origin',
      redirect: 'error',
    });
  } catch {
    throw new ApiError(
      'Cannot reach Django. Check your connection and try again.',
      0,
    );
  }
  const isJson = response.headers
    .get('content-type')
    ?.includes('application/json');
  const data = isJson ? await response.json() : null;
  if (!response.ok) {
    let message = data?.message || 'The request could not be completed.';
    if (response.status === 401) {
      message = 'Your session has expired. Sign in again.';
      window.dispatchEvent(new Event('vert-session-expired'));
    }
    if (response.status === 403)
      message =
        'Access denied or security token expired. Refresh and try again.';
    if (response.status === 404)
      message = 'The requested record was not found.';
    const error = new ApiError(message, response.status, data?.errors);
    if (
      data?.continue_url?.startsWith('/accounts/') &&
      !data.continue_url.startsWith('//')
    )
      error.continueUrl = data.continue_url;
    throw error;
  }
  if (!isJson || !data)
    throw new ApiError(
      'Django returned an unexpected response. No save was confirmed.',
      502,
    );
  if (data.csrf_token) csrfToken = data.csrf_token;
  return data;
}

export const authApi = {
  session: () => request('/api/frontend/session/'),
  login: (values) =>
    request('/api/frontend/login/', {
      method: 'POST',
      body: JSON.stringify(values),
    }),
  logout: () =>
    request('/api/frontend/logout/', { method: 'POST', body: '{}' }),
};

export class IntegrationPending extends Error {
  constructor(feature) {
    super(`Backend integration pending — ${feature} is not available yet.`);
    this.pending = true;
  }
}

function pending(feature) {
  return Promise.reject(new IntegrationPending(feature));
}

// Record routes live in apps/vert_core/frontend_api.py
// Django checks the session, the account's role and every value again on each request.
const API = '/api/frontend';
const one = (resource, id) => `${API}/${resource}/${encodeURIComponent(id)}/`;
const send = (path, method, values) =>
  request(path, { method, body: JSON.stringify(values) });
// With an id the record is updated (PATCH); without one it is created (POST).
const save = (resource) => (values, id) =>
  id
    ? send(one(resource, id), 'PATCH', values)
    : send(`${API}/${resource}/`, 'POST', values);

// BACKEND TODO: Register needs provider enrollment/clinic rules and account responses;
// Recovery pages need email-reset and single-use token contracts; allauth HTML exists.
// BACKEND TODO: AuditHistory needs an administrator-only read API with actor,
// timestamp, action and target. Backend must log every protected read and write.
// BACKEND TODO: Pet photo upload, server search and pagination are not built yet.
// Replace the remaining pending functions only after agreeing and implementing contracts.
export const recordsApi = {
  dashboard: () => request(`${API}/dashboard/`),
  owners: () => request(`${API}/owners/`),
  owner: (id) => request(one('owners', id)),
  saveOwner: save('owners'),
  pets: () => request(`${API}/pets/`),
  pet: (id) => request(one('pets', id)),
  savePet: save('pets'),
  clinics: () => request(`${API}/clinics/`),
  clinic: (id) => request(one('clinics', id)),
  // Clinics are added in Django admin, so there is no create route.
  saveClinic: (values, id) =>
    id ? send(one('clinics', id), 'PATCH', values) : pending('adding clinics'),
  visits: () => request(`${API}/visits/`),
  visit: (id) => request(one('visits', id)),
  saveVisit: save('visits'),
  medication: (id) => request(one('medications', id)),
  saveMedication: save('medications'),
  options: () => request(`${API}/options/`),
  register: (_values) => pending('provider enrollment'),
  recover: (_values) => pending('requesting a password reset from this form'),
  reset: (_values) => pending('validating and using this reset link'),
  audit: () => pending('reviewing audit history'),
};

// A capability is on only where a real Django route and its permission check exist.
export const integrated = {
  owners: true,
  pets: true,
  clinics: true,
  visits: true,
  medications: true,
  registration: false,
  recovery: false,
  reset: false,
  audit: false,
};
