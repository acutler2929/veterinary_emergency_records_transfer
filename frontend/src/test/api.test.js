import { afterEach, describe, expect, it, vi } from 'vitest';
import { authApi, integrated, recordsApi, request } from '../services/api';
afterEach(() => vi.unstubAllGlobals());
function response(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('Django request boundary', () => {
  it('uses session cookies and rotated CSRF tokens for writes', async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(response({ csrf_token: 'first' }))
      .mockResolvedValueOnce(
        response({ csrf_token: 'rotated', user: { id: 1 } }),
      )
      .mockResolvedValueOnce(response({ user: null }));
    vi.stubGlobal('fetch', fetch);
    await authApi.session();
    await authApi.login({ login: 'provider', password: 'secret' });
    await authApi.logout();
    expect(fetch.mock.calls[1][1]).toMatchObject({
      credentials: 'same-origin',
      redirect: 'error',
      headers: { 'X-CSRFToken': 'first' },
    });
    expect(fetch.mock.calls[2][1].headers['X-CSRFToken']).toBe('rotated');
  });
  it.each([401, 403, 404, 500])(
    'handles HTTP %s without success',
    async (status) => {
      vi.stubGlobal(
        'fetch',
        vi.fn().mockResolvedValue(response({ message: 'Failure' }, status)),
      );
      await expect(request('/verified-test-endpoint/')).rejects.toMatchObject({
        status,
      });
    },
  );
  it('never accepts HTML as confirmation of a save', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          new Response('<html>Login</html>', {
            headers: { 'Content-Type': 'text/html' },
          }),
        ),
    );
    await expect(request('/verified-test-endpoint/', { method: 'POST', body: '{}' })).rejects.toThrow(
      'No save was confirmed',
    );
  });
  it('handles an unreachable server', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockRejectedValue(new TypeError('Network failure')),
    );
    await expect(authApi.session()).rejects.toMatchObject({ status: 0 });
  });
  it('loads the authorized dashboard from Django', async () => {
    const data = { patients: [], recent_records: [], upcoming_visits: [], owners: [] };
    const fetch = vi.fn().mockResolvedValue(response(data));
    vi.stubGlobal('fetch', fetch);
    await expect(recordsApi.dashboard()).resolves.toEqual(data);
    expect(fetch.mock.calls[0][0]).toBe('/api/frontend/dashboard/');
    expect(fetch.mock.calls[0][1]).toMatchObject({ credentials: 'same-origin' });
  });
  it('reads records and options from their Django routes', async () => {
    const fetch = vi.fn(async () => response([]));
    vi.stubGlobal('fetch', fetch);
    await recordsApi.owners();
    await recordsApi.pet(7);
    await recordsApi.visits();
    await recordsApi.medications(7);
    await recordsApi.medication(3);
    await recordsApi.options();
    expect(fetch.mock.calls.map(([path]) => path)).toEqual([
      '/api/frontend/owners/',
      '/api/frontend/pets/7/',
      '/api/frontend/visits/',
      '/api/frontend/medications/?pet_id=7',
      '/api/frontend/medications/3/',
      '/api/frontend/options/',
    ]);
  });
  it('keeps the pending audit operation off the network', async () => {
    const fetch = vi.fn();
    vi.stubGlobal('fetch', fetch);
    await expect(recordsApi.audit()).rejects.toMatchObject({ pending: true });
    expect(fetch).not.toHaveBeenCalled();
    expect(integrated).toMatchObject({ registration: true, audit: false });
  });
  it('starts a CSRF session before posting a provider enrollment request', async () => {
    const submitted = { name: 'Jamie Smith', email: 'jamie@example.test', clinic_id: 'Test clinic',
      password: 'Sample-value-2026!', confirm_password: 'Sample-value-2026!' };
    const fetch = vi.fn()
      .mockResolvedValueOnce(response({ csrf_token: 'registration-token' }))
      .mockResolvedValueOnce(response({ confirmed: true, status: 'pending' }, 202));
    vi.stubGlobal('fetch', fetch);
    await expect(authApi.register(submitted)).resolves.toMatchObject({ confirmed: true, status: 'pending' });
    expect(fetch).toHaveBeenNthCalledWith(1, '/api/frontend/session/', expect.anything());
    expect(fetch).toHaveBeenNthCalledWith(2, '/api/frontend/register/', expect.objectContaining({
      credentials: 'same-origin',
      method: 'POST',
      headers: expect.objectContaining({ 'X-CSRFToken': 'registration-token' }),
      body: JSON.stringify(submitted),
    }));
  });
  it('creates, updates and archives records through the Django API', async () => {
    const fetch = vi.fn(async () => response({ id: 42 }));
    vi.stubGlobal('fetch', fetch);
    const updated_at = '2026-12-02T14:00:00Z';
    await expect(recordsApi.saveOwner({ first_name: 'Test', last_name: 'Owner' })).resolves.toEqual({ id: 42 });
    await recordsApi.saveMedication({ status: 'inactive', updated_at }, 42);
    await recordsApi.archiveVisit(42, updated_at);
    await recordsApi.saveClinic({ name: 'Sample Clinic', updated_at }, 2);
    expect(fetch).toHaveBeenNthCalledWith(1, '/api/frontend/owners/', expect.objectContaining({ method: 'POST' }));
    expect(fetch).toHaveBeenNthCalledWith(2, '/api/frontend/medications/42/', expect.objectContaining({
      method: 'PATCH', body: JSON.stringify({ status: 'inactive', updated_at }),
    }));
    expect(fetch).toHaveBeenNthCalledWith(3, '/api/frontend/visits/42/', expect.objectContaining({
      method: 'DELETE', body: JSON.stringify({ updated_at }),
    }));
    expect(fetch).toHaveBeenNthCalledWith(4, '/api/frontend/clinics/2/', expect.objectContaining({ method: 'PATCH' }));
  });
  it('searches the catalog with encoded query parameters and session cookies', async () => {
    const results = [{ id: 'signed-example', name: 'Catalog product', clinical_attention: 'NOT_REVIEWED' }];
    const fetch = vi.fn(async () => response({ results }));
    vi.stubGlobal('fetch', fetch);
    const { signal } = new AbortController();
    await expect(recordsApi.searchMedications('A & B', { signal })).resolves.toEqual(results);
    expect(fetch).toHaveBeenCalledWith('/api/medications/catalog/?q=A+%26+B', expect.objectContaining({
      credentials: 'same-origin',
      signal,
    }));
    await recordsApi.searchMedications('Catalog product', { exact: true });
    expect(fetch.mock.calls[1][0]).toBe('/api/medications/catalog/?q=Catalog+product&exact=1');
  });
  it('can include a catalog warning alongside available results', async () => {
    const data = { results: [], warning: 'The FDA search is unavailable.' };
    vi.stubGlobal('fetch', vi.fn(async () => response(data)));
    await expect(recordsApi.searchMedications('carprofen', { includeStatus: true })).resolves.toEqual(data);
  });
});
