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
  // A FormData upload sets its own multipart Content-Type.
  if (options.body && !(options.body instanceof FormData)) headers['Content-Type'] = 'application/json';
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
  const data = isJson ? await response.json().catch(() => null) : null;
  if (!response.ok) {
    let message = data?.message || 'The request could not be completed.';
    if (response.status === 401) {
      message = 'Your session has expired. Sign in again.';
      window.dispatchEvent(new Event('vert-session-expired'));
    }
    if (response.status === 403 && !data?.message)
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
      !options.method || options.method === 'GET'
        ? 'Django returned an unexpected response. Try again in a moment.'
        : 'Django returned an unexpected response. No save was confirmed.',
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
  async register(values) {
    await authApi.session();
    return request('/api/frontend/register/', {
      method: 'POST',
      body: JSON.stringify(values),
    });
  },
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

const recordApiPath = '/api/frontend';

function recordPath(resource, id) {
  const collection = `${recordApiPath}/${resource}/`;
  return id == null ? collection : `${collection}${encodeURIComponent(id)}/`;
}

function send(path, method, values) {
  return request(path, { method, body: JSON.stringify(values) });
}

function save(resource) {
  return (values, id) =>
    send(recordPath(resource, id), id == null ? 'POST' : 'PATCH', values);
}

function archive(resource) {
  return (id, updatedAt) =>
    send(recordPath(resource, id), 'DELETE', { updated_at: updatedAt });
}

// Django scopes each read and checks the role, version, and payload on writes.
export const recordsApi = {
  dashboard: (clinicId) => request(recordPath('dashboard') + (
    clinicId ? `?${new URLSearchParams({ clinic_id: clinicId })}` : ''
  )),
  owners: () => request(recordPath('owners')),
  owner: (id) => request(recordPath('owners', id)),
  saveOwner: save('owners'),
  archiveOwner: archive('owners'),
  pets: () => request(recordPath('pets')),
  pet: (id) => request(recordPath('pets', id)),
  savePet: save('pets'),
  archivePet: archive('pets'),
  uploadPetPhoto: (id, file) => {
    const body = new FormData();
    body.append('photo', file);
    return request(`${recordPath('pets', id)}photo/`, { method: 'POST', body });
  },
  removePetPhoto: (id) => request(`${recordPath('pets', id)}photo/`, { method: 'DELETE' }),
  clinics: () => request(recordPath('clinics')),
  clinic: (id) => request(recordPath('clinics', id)),
  saveClinic: save('clinics'),
  visits: () => request(recordPath('visits')),
  visit: (id) => request(recordPath('visits', id)),
  saveVisit: save('visits'),
  archiveVisit: archive('visits'),
  medications: (petId) => request(recordPath('medications') + (
    petId == null ? '' : `?${new URLSearchParams({ pet_id: petId })}`
  )),
  medication: (id) => request(recordPath('medications', id)),
  saveMedication: save('medications'),
  archiveMedication: archive('medications'),
  searchMedications: (query, { signal, exact = false, includeStatus = false } = {}) => {
    const params = new URLSearchParams({ q: query });
    if (exact) params.set('exact', '1');
    return request(`/api/medications/catalog/?${params}`, { signal })
      .then((data) => includeStatus ? data : data.results);
  },
  options: () => request(recordPath('options')),
  audit: () => pending('reviewing audit history'),
};

// Live saves still require the account and record permissions returned by Django.
export const integrated = {
  owners: true,
  pets: true,
  clinics: true,
  visits: true,
  medications: true,
  registration: true,
  audit: false,
};
