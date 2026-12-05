import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';
import App from '../App';
import { AuthContext, AuthProvider } from '../context/AuthContext';
import { authApi, recordsApi } from '../services/api';

afterEach(() => vi.restoreAllMocks());

function renderApp(path, auth = {}) {
  const value = {
    loading: false,
    user: { id: 1, name: 'Test provider', username: 'test' },
    permissions: {},
    loginLabel: 'Username',
    login: vi.fn(),
    logout: vi.fn(),
    ...auth,
  };
  render(
    <MemoryRouter initialEntries={[path]}>
      <AuthContext.Provider value={value}>
        <App />
      </AuthContext.Provider>
    </MemoryRouter>,
  );
  return value;
}
describe('provider navigation and integration states', () => {
  it('keeps supplied active medications prominent even if the finding flag is missing', async () => {
    vi.spyOn(recordsApi, 'pet').mockResolvedValue({ id: 42, name: 'Test patient', medications: [{ id: 12, name: 'Recorded medicine', active: true }] });
    renderApp('/pets/42');
    await screen.findByRole('heading', { name: /Test patient/, level: 1 });
    const critical = screen.getByRole('heading', { name: 'Active medications' }).parentElement;
    expect(within(critical).getByText('Recorded medicine')).toBeInTheDocument();
    expect(within(critical).queryByText('Not recorded')).not.toBeInTheDocument();
  });
  it.each([
    ['unknown', '', 'Not recorded'],
    ['absent', '', 'Confirmed absence'],
    ['recorded', 'Prior procedure from referral', 'Prior procedure from referral'],
  ])('shows completed procedure visits alongside the %s manual finding', async (state, text, label) => {
    vi.spyOn(recordsApi, 'pet').mockResolvedValue({
      id: 42,
      name: 'Pepper',
      critical: { procedures: { state, text } },
      visits: [
        { id: 8, entry_type: 'procedure', status: 'completed', reason: 'Procedure record', occurred_at: '2026-12-02' },
        { id: 9, entry_type: 'procedure', status: 'scheduled', reason: 'Scheduled procedure' },
        { id: 10, entry_type: 'checkup', status: 'completed', reason: 'Annual exam' },
      ],
    });
    renderApp('/pets/42');
    const procedures = (await screen.findByRole('heading', { name: 'Recent major procedures' })).parentElement;
    expect(within(procedures).getByText(`Manual recording: ${label}`)).toBeInTheDocument();
    expect(within(procedures).getByRole('link', { name: /Procedure record/ })).toHaveAttribute('href', '/visits/8');
    expect(within(procedures).queryByText('Scheduled procedure')).not.toBeInTheDocument();
    expect(within(procedures).queryByText('Annual exam')).not.toBeInTheDocument();
  });
  it('redirects unauthenticated record requests to sign in', async () => {
    renderApp('/pets/42', { user: null });
    expect(
      await screen.findByRole('heading', { name: 'Welcome back' }),
    ).toBeInTheDocument();
    expect(
      screen.queryByText('Critical Medical Information'),
    ).not.toBeInTheDocument();
  });
  it('keeps protected data hidden while checking the session', () => {
    renderApp('/', { loading: true, user: null });
    expect(screen.getByRole('status')).toHaveTextContent(
      'Checking your Django session',
    );
  });
  it('uses the session response role for the live account screen', async () => {
    vi.spyOn(authApi, 'session').mockResolvedValue({
      user: { id: 4, name: 'Test account', username: 'test-owner' },
      role: 'pet_owner',
      permissions: { owners_read: true, pets_read: true },
    });
    render(
      <MemoryRouter initialEntries={['/account']}>
        <AuthProvider><App /></AuthProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText('Pet owner')).toBeInTheDocument();
    expect(screen.queryByText('Awaiting approval')).not.toBeInTheDocument();
  });
  it('validates login, handles auth failures, and never stores credentials', async () => {
    const user = userEvent.setup();
    const auth = renderApp('/login', {
      user: null,
      login: vi.fn().mockRejectedValue(new Error('Invalid credentials')),
    });
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(auth.login).not.toHaveBeenCalled();
    await user.type(screen.getByLabelText(/Username/), 'provider');
    await user.type(screen.getByLabelText(/Password/), 'wrong');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText('Invalid credentials')).toBeInTheDocument();
    expect(localStorage.length).toBe(0);
  });
  it('replaces a stale connection error when the login service becomes reachable', async () => {
    const user = userEvent.setup();
    vi.spyOn(authApi, 'session')
      .mockRejectedValueOnce(new Error('Cannot reach Django.'))
      .mockResolvedValueOnce({ user: null });
    vi.spyOn(authApi, 'login').mockRejectedValue(new Error('Sign-in failed. Check your account details.'));
    render(
      <MemoryRouter initialEntries={['/login']}>
        <AuthProvider><App /></AuthProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText('Cannot reach Django.')).toBeInTheDocument();
    await user.type(screen.getByLabelText(/^Username/), 'example');
    await user.type(screen.getByLabelText(/^Password/), 'sample-password');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText(/sign-in failed/i)).toBeInTheDocument();
    expect(screen.queryByText('Cannot reach Django.')).not.toBeInTheDocument();
  });
  it('shows dashboard failures without fake counts and retries the live data request', async () => {
    const user = userEvent.setup();
    const dashboard = vi.spyOn(recordsApi, 'dashboard')
      .mockRejectedValueOnce(new Error('Temporary connection failure'))
      .mockResolvedValueOnce({ patients: [{ id: 12, name: 'Pepper' }], recent_records: [], upcoming_visits: [] });
    renderApp('/');
    expect(await screen.findByText('Temporary connection failure')).toBeInTheDocument();
    expect(screen.getAllByText('—')).toHaveLength(3);
    await user.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('link', { name: /Pepper/ })).toHaveAttribute('href', '/pets/12');
    expect(dashboard).toHaveBeenCalledTimes(2);
  });
  it('links recent authorized clinical activity to its record', async () => {
    vi.spyOn(recordsApi, 'dashboard').mockResolvedValue({
      patients: [{ id: 12, name: 'Pepper' }],
      recent_records: [{
        id: 12, name: 'Pepper',
        latest_clinical_activity: { type: 'visit', id: 55, name: 'Annual exam', date: '2026-12-02' },
      }],
    });
    renderApp('/');
    const activity = (await screen.findByText('Annual exam')).closest('a');
    expect(activity).toHaveTextContent('Pepper');
    expect(activity).toHaveAttribute('href', '/visits/55');
  });
  it('uses clinic totals even when the dashboard lists are shorter or personal', async () => {
    vi.spyOn(recordsApi, 'dashboard').mockResolvedValue({
      patients: [],
      upcoming_visits: [],
      upcoming_visit_count: 8,
      recent_records: [],
      recent_record_count: 12,
    });
    renderApp('/');
    const upcoming = (await screen.findAllByText('Upcoming visits', { exact: true }))
      .find((element) => element.tagName === 'P');
    expect(within(upcoming.parentElement).getByText('8')).toBeInTheDocument();
    const recent = screen.getByText('Recent records', { exact: true });
    expect(within(recent.parentElement).getByText('12')).toBeInTheDocument();
    expect(screen.getByText('No recent records available')).toBeInTheDocument();
  });
  it('keeps pet owner history readable and hides provider and archive actions', async () => {
    vi.spyOn(recordsApi, 'pet').mockResolvedValue({
      id: 42, name: 'Pepper', permissions: { update: false, archive: false },
      visits: [{ id: 8, status_label: 'Completed', reason: 'Annual exam', occurred_at: '2026-12-02' }],
      medications: [{ id: 9, name: 'Recorded medicine', active: true }],
    });
    renderApp('/pets/42', {
      user: { id: 4, name: 'Pet owner', role: 'pet_owner' },
      permissions: { owners_read: true, pets_read: true, visits_read: true, clinics_read: false },
    });
    expect(await screen.findByRole('link', { name: /Annual exam/ })).toHaveAttribute('href', '/visits/8');
    expect(screen.queryByRole('link', { name: 'Veterinary Clinics' })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /Edit pet|Create visit|Add medication/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Archive pet' })).not.toBeInTheDocument();
  });
  it('requires archive confirmation, displays a failure, and refreshes the directory on success', async () => {
    const user = userEvent.setup();
    const version = '2026-12-02T12:00:00.000001+00:00';
    vi.spyOn(recordsApi, 'pet').mockResolvedValue({
      id: 42, name: 'Pepper', updated_at: version, permissions: { update: true, archive: true },
    });
    const pets = vi.spyOn(recordsApi, 'pets').mockResolvedValue([]);
    const archive = vi.spyOn(recordsApi, 'archivePet')
      .mockRejectedValueOnce(new Error('Archive temporarily unavailable'))
      .mockResolvedValueOnce({ id: 42, archived_at: '2026-12-02T13:30:00Z' });
    renderApp('/pets/42');
    await user.click(await screen.findByRole('button', { name: 'Archive pet' }));
    expect(archive).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Confirm archive' }));
    expect(await screen.findByText('Archive temporarily unavailable')).toBeInTheDocument();
    expect(archive).toHaveBeenCalledWith(42, version);
    await user.click(screen.getByRole('button', { name: 'Confirm archive' }));
    expect(await screen.findByText('The pet was archived.')).toBeInTheDocument();
    expect(await screen.findByRole('heading', { name: 'No pet records available' })).toBeInTheDocument();
    expect(pets).toHaveBeenCalledTimes(1);
  });
  it('keeps form input on failure and disables unsaved backend actions', async () => {
    const user = userEvent.setup();
    renderApp('/owners/new');
    await user.type(screen.getByLabelText(/First name/), 'Jamie');
    await user.type(screen.getByLabelText(/Last name/), 'Smith');
    await user.type(screen.getByLabelText(/^Email/), 'broken');
    await user.click(screen.getByRole('button', { name: 'Check form' }));
    expect(
      await screen.findByText('Enter a valid email address.'),
    ).toBeInTheDocument();
    expect(screen.getByLabelText(/First name/)).toHaveValue('Jamie');
    expect(screen.getByRole('button', { name: 'Save record' })).toBeDisabled();
    expect(
      screen.queryByText(/confirmed this record was saved/),
    ).not.toBeInTheDocument();
  });
  it('distinguishes unknown findings from confirmed absence', async () => {
    renderApp('/preview/pets/sample-pet', { user: null });
    expect(
      await screen.findByRole('heading', {
        name: 'Critical Medical Information',
      }),
    ).toBeInTheDocument();
    const chronic = screen.getByRole('heading', {
      name: 'Chronic conditions',
    }).parentElement;
    expect(within(chronic).getByText('Not recorded')).toBeInTheDocument();
    const procedures = screen.getByRole('heading', {
      name: 'Recent major procedures',
    }).parentElement;
    expect(
      within(procedures).getByText('Confirmed absence'),
    ).toBeInTheDocument();
    expect(screen.getByText('Sample preview · read-only.')).toBeInTheDocument();
  });
  it('navigates owner → pet → visit → medication in the separate sample preview', async () => {
    const user = userEvent.setup();
    renderApp('/preview/owners/sample-owner', { user: null });
    await user.click(await screen.findByRole('link', { name: /Morgan, Mochi, 555-0104 Dog/ }));
    await user.click(
      await screen.findByRole('link', { name: /Sample scheduled.*Oct/ }),
    );
    expect(
      await screen.findByRole('heading', { name: 'Visit documentation' }),
    ).toBeInTheDocument();
    await user.click(screen.getByRole('link', { name: 'Add medication' }));
    expect(
      await screen.findByRole('heading', { name: 'Create medication' }),
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Save record' })).toBeDisabled();
  });
  it('filters sample owner lists and shows empty search results', async () => {
    const user = userEvent.setup();
    renderApp('/preview/owners', { user: null });
    expect(
      await screen.findByRole('link', { name: 'View Morgan, Alex, 555-0104' }),
    ).toBeInTheDocument();
    await user.type(screen.getByRole('searchbox'), 'missing');
    expect(screen.getByText('No matching records')).toBeInTheDocument();
  });
  it('handles denied API reads and exposes retry', async () => {
    vi.spyOn(recordsApi, 'owners').mockRejectedValue(
      new Error('Access denied'),
    );
    renderApp('/owners');
    expect(await screen.findByText('Access denied')).toBeInTheDocument();
    expect(
      screen.getByRole('button', { name: 'Try again' }),
    ).toBeInTheDocument();
  });
  it('does not call the audit API without administrator permission', async () => {
    const audit = vi.spyOn(recordsApi, 'audit');
    renderApp('/audit');
    expect(
      screen.getByText(/Administrator permission is required/),
    ).toBeInTheDocument();
    await act(async () => {});
    expect(audit).not.toHaveBeenCalled();
  });
  it.each([
    ['/forgot-password', 'Open account recovery'],
    ['/reset-password', 'Request a new recovery link'],
  ])(
    'links %s to the Django password recovery form',
    (path, label) => {
      renderApp(path, { user: null });
      expect(screen.getByRole('link', { name: label })).toHaveAttribute('href', '/accounts/password/reset/');
    },
  );
  it('preserves registration fields on a validation error and confirms a retried request', async () => {
    const user = userEvent.setup();
    const error = Object.assign(new Error('Check the highlighted fields.'), {
      errors: { clinic_id: ['Enter the clinic name or identifier.'] },
    });
    const register = vi.spyOn(authApi, 'register')
      .mockRejectedValueOnce(error)
      .mockResolvedValueOnce({
        confirmed: true,
        status: 'pending',
        message: 'Your request will be reviewed before clinic access is granted.',
      });
    renderApp('/register', { user: null });
    const values = {
      'Full name': 'Jamie Smith',
      Email: 'jamie@example.test',
      'Clinic name or identifier': 'Test clinic',
      Password: 'Sample-value-2026!',
      'Confirm password': 'Sample-value-2026!',
    };
    for (const [label, value] of Object.entries(values)) {
      await user.type(screen.getByLabelText(new RegExp(`^${label}`), { selector: 'input' }), value);
    }
    await user.click(screen.getByRole('button', { name: 'Register' }));
    expect(await screen.findByText('Enter the clinic name or identifier.')).toBeInTheDocument();
    expect(screen.getByLabelText(/^Full name/)).toHaveValue(values['Full name']);
    const clinic = screen.getByLabelText(/^Clinic name or identifier/);
    await user.clear(clinic);
    await user.type(clinic, 'Test Veterinary Clinic');
    await user.click(screen.getByRole('button', { name: 'Register' }));
    expect(await screen.findByText(/request will be reviewed/)).toBeInTheDocument();
    expect(register).toHaveBeenLastCalledWith({
      name: values['Full name'], email: values.Email, clinic_id: 'Test Veterinary Clinic',
      password: values.Password, confirm_password: values['Confirm password'],
    });
    expect(screen.getByRole('link', { name: 'Sign in' })).toBeVisible();
    expect(screen.queryByRole('heading', { name: 'Dashboard' })).not.toBeInTheDocument();
    expect(screen.queryByLabelText('Password', { exact: false })).not.toBeInTheDocument();
  });
  it('shows the enrollment status without calling the records API for a pending applicant', async () => {
    const dashboard = vi.spyOn(recordsApi, 'dashboard');
    renderApp('/', { enrollmentStatus: 'pending' });
    expect(await screen.findByText(/provider request is awaiting approval/)).toBeInTheDocument();
    expect(dashboard).not.toHaveBeenCalled();
    expect(screen.queryByRole('link', { name: 'Create visit' })).not.toBeInTheDocument();
  });
  it.each([
    '/pets/new',
    '/visits/new',
    '/medications/new',
    '/owners/1/edit',
    '/pets/1/edit',
    '/visits/1/edit',
    '/medications/1/edit',
    '/clinics/1/edit',
  ])('form %s renders without an operational save', async (path) => {
    renderApp(path);
    expect(
      await screen.findByRole('button', { name: 'Save record' }),
    ).toBeDisabled();
  });
});
