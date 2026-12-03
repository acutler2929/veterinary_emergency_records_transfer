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
    await expect(request('/verified-test-endpoint/')).rejects.toThrow(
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
  it('loads the dashboard from django', async () => {
    const data = { patients: [], recent_records: [], upcoming_visits:[], owners: [] };
    const fetch = vi.fn().mockResolvedValue(response(data));
    vi.stubGlobal('fetch', fetch);
    await expect(recordsApi.dashboard()).resolves.toEqual(data);
    expect(fetch.mock.calls[0][0]).toBe('/api/frontend/dashboard/');
    expect(fetch.mock.calls[0][1]).toMatchObject({ credentials: 'same-origin' });
  })
  it('reads records from their django routes', async () => {
    const fetch = vi.fn().mockImplementation(async () => response([]));
    vi.stubGlobal('fetch', fetch);
    await recordsApi.owners();
    await recordsApi.pet(7);
    await recordsApi.visits();
    await recordsApi.medication(3);
    await recordsApi.options();
    expect(fetch.mock.calls.map((call) => call[0])).toEqual([
      '/api/frontend/owners/',
      '/api/frontend/pets/7/',
      '/api/frontend/visits/',
      '/api/frontend/medications/3/',
      '/api/frontend/options/',
    ]);
  });
  it('creates with POST and updates with PATCH', async () => {
    const fetch = vi.fn().mockImplementation(async () => response({ id: 5 }));
    vi.stubGlobal('fetch', fetch);
    await expect(recordsApi.saveOwner({ name: 'Alex Morgan' })).resolves.toEqual({ id: 5 });
    await recordsApi.saveOwner({ name: 'Alex Morgan' }, 5);
    await recordsApi.saveClinic({ name: 'Sample Clinic' }, 2);
    expect(fetch.mock.calls.map((call) => [call[0], call[1].method])).toEqual([
      ['/api/frontend/owners/', 'POST'],
      ['/api/frontend/owners/5/', 'PATCH'],
      ['/api/frontend/clinics/2/', 'PATCH'],
    ]);
    expect(JSON.parse(fetch.mock.calls[0][1].body)).toEqual({ name: 'Alex Morgan' });
    expect(fetch.mock.calls[0][1].headers).toHaveProperty('X-CSRFToken');
  });
  it('operations without a django route stay pending and issue no request', async () => {
    const fetch = vi.fn();
    vi.stubGlobal('fetch', fetch);
    for (const name of ['register', 'recover', 'reset', 'audit']) {
      await expect(recordsApi[name]({})).rejects.toMatchObject({ pending: true });
    }
    await expect(recordsApi.saveClinic({ name: 'New' })).rejects.toMatchObject({ pending: true });
    expect(fetch).not.toHaveBeenCalled();
    expect(integrated).toMatchObject({
      registration: false,
      recovery: false,
      reset: false,
      audit: false,
    });
  });
});
