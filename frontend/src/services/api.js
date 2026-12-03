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

function recordPath(resource, id) {
  return `/api/frontend/${resource}/${id == null ? '' : `${encodeURIComponent(id)}/`}`;
}

function save(resource, values, id) {
  return request(recordPath(resource, id), {
    method: id == null ? 'POST' : 'PATCH',
    body: JSON.stringify(values),
  });
}

function archive(resource, id, updatedAt) {
  return request(recordPath(resource, id), {
    method: 'DELETE',
    body: JSON.stringify({ updated_at: updatedAt }),
  });
}

export const recordsApi = {
  dashboard: () => request('/api/frontend/dashboard/'),
  owners: () => request(recordPath('owners')),
  owner: (id) => request(recordPath('owners', id)),
  saveOwner: (values, id) => save('owners', values, id),
  archiveOwner: (id, updatedAt) => archive('owners', id, updatedAt),
  pets: () => request(recordPath('pets')),
  pet: (id) => request(recordPath('pets', id)),
  savePet: (values, id) => save('pets', values, id),
  archivePet: (id, updatedAt) => archive('pets', id, updatedAt),
  clinics: () => request(recordPath('clinics')),
  clinic: (id) => request(recordPath('clinics', id)),
  saveClinic: (values, id) => save('clinics', values, id),
  visits: () => request(recordPath('visits')),
  visit: (id) => request(recordPath('visits', id)),
  saveVisit: (values, id) => save('visits', values, id),
  archiveVisit: (id, updatedAt) => archive('visits', id, updatedAt),
  medications: (petId) => request(recordPath('medications') + (
    petId == null ? '' : `?${new URLSearchParams({ pet_id: petId })}`
  )),
  medication: (id) => request(recordPath('medications', id)),
  saveMedication: (values, id) => save('medications', values, id),
  archiveMedication: (id, updatedAt) => archive('medications', id, updatedAt),
  searchMedications: (query, { signal, exact = false } = {}) => {
    const params = new URLSearchParams({ q: query });
    if (exact) params.set('exact', '1');
    return request(`/api/medications/catalog/?${params}`, { signal })
      .then(({ results }) => results);
  },
  options: () => request('/api/frontend/options/'),
  register: (_values) => pending('provider enrollment'),
  recover: (_values) => pending('requesting a password reset from this form'),
  reset: (_values) => pending('validating and using this reset link'),
  audit: () => pending('reviewing audit history'),
};

// Live saves still require the account and record permissions returned by Django.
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
