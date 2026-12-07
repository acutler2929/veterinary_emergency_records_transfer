import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';
import { AuthContext } from '../context/AuthContext';
import { initialValues, editValues } from '../forms/RecordForm';
import { formDefinitions } from '../forms/fields';
import { integrated, recordsApi } from '../services/api';
import { normalizeValues, validate } from '../utils/validation';
import { lookupText, ownerLabel, petLabel, petOwner } from '../utils/labels';

afterEach(() => vi.restoreAllMocks());

function TestApp({ path = '/', user = { id: 1, name: 'Provider' }, permissions = {} }) {
  return (
    <MemoryRouter initialEntries={[path]}>
      <AuthContext.Provider value={{ user, permissions, loading: false }}>
        <App />
      </AuthContext.Provider>
    </MemoryRouter>
  );
}
const defaultOrder = ['Dashboard', 'Pet Owners', 'Pet Records', 'Visits', 'Veterinary Clinics'];
const previewKey = 'vert:navigation:preview';
function menuLabels() {
  return within(screen.getByRole('navigation', { name: 'Main navigation' }))
    .getAllByRole('link').map((link) => link.textContent);
}

function dragMenuItem(label, targetLabel) {
  const nav = within(screen.getByRole('navigation', { name: 'Main navigation' }));
  const handle = nav.getByRole('button', { name: `Drag ${label} to reorder` });
  const target = nav.getByRole('link', { name: targetLabel, exact: true }).closest('.nav-item');
  const dataTransfer = { setData: vi.fn() };
  fireEvent.dragStart(handle, { dataTransfer });
  fireEvent.dragOver(target, { dataTransfer });
  fireEvent.drop(target, { dataTransfer });
  fireEvent.dragEnd(handle, { dataTransfer });
}

describe('shared branding and identification', () => {
  it.each([
    [{ id: 1, name: 'Elena Marsh', role: 'veterinarian', clinic_name: 'Lakeshore Animal Hospital' }, 'Lakeshore Animal Hospital'],
    [{ id: 2, name: 'Site Admin', role: 'admin', clinic_name: null }, 'All clinics'],
  ])('welcomes the signed-in person by name with their clinic underneath', async (user, clinic) => {
    vi.spyOn(recordsApi, 'dashboard').mockResolvedValue({ patients: [], owners: [], upcoming_visits: [], recent_records: [] });
    render(<TestApp user={user} />);
    expect(await screen.findByRole('heading', { name: `Welcome, ${user.name}`, level: 1 })).toBeInTheDocument();
    expect(screen.getByText(clinic, { exact: true })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Dashboard', level: 1 })).not.toBeInTheDocument();
    expect(screen.queryByText('Welcome to VERT')).not.toBeInTheDocument();
  });
  it('shares the full text logo across login and sidebar and uses the exact slogan', async () => {
    const view = render(<TestApp path="/login" user={null} />);
    const brandName = 'VERT Veterinary Emergency Record Transfer';
    expect(screen.getByRole('link', { name: brandName })).toHaveAttribute('href', '/login');
    expect(screen.getByRole('heading', {
      name: 'Immediate remote access so your team can focus on the care ahead.',
    })).toBeInTheDocument();
    expect(screen.queryByText(/A clearer view of every patient/)).not.toBeInTheDocument();
    expect(document.querySelector('.brand-symbol')).toBeNull();
    view.unmount();
    render(<TestApp path="/preview/" user={null} />);
    expect(screen.getByRole('link', { name: brandName })).toHaveAttribute('href', '/preview/');
    expect(screen.getByRole('heading', { name: 'Dashboard', level: 1 })).toBeInTheDocument();
    expect(screen.getByText('Welcome to VERT', { exact: true })).toBeInTheDocument();
    expect(screen.queryByText('Care workspace')).not.toBeInTheDocument();
    await screen.findByRole('heading', { name: 'Search for a patient or owner' });
  });

  it('formats separate names and preserves legacy full names without guessing', () => {
    const owner = { id: 19, first_name: 'John', last_name: 'Smith', phone: '269-555-1234' };
    expect(ownerLabel(owner)).toBe('Smith, John, 269-555-1234');
    expect(petLabel({ name: 'Buddy' }, owner)).toBe('Smith, Buddy, 269-555-1234');
    expect(ownerLabel({ name: 'Mary Ann Smith' })).toBe('Mary Ann Smith');
    expect(petLabel({ name: 'Buddy', owner_name: 'Mary Ann Smith' }))
      .toBe('Mary Ann Smith, Buddy');
    expect(petLabel({ name: 'Buddy', owner_id: 19 }, petOwner({ owner_id: 19 }, [owner])))
      .toBe('Smith, Buddy, 269-555-1234');
    expect(lookupText({ ...owner, pets: [{ name: 'Buddy' }] })).toContain('buddy');
  });

  it('retains multiple pets under the owner and preselects the owner for Add pet', async () => {
    const user = userEvent.setup();
    render(<TestApp path="/preview/owners/sample-owner" user={null} />);
    await screen.findByRole('heading', { name: 'Morgan, Alex, 555-0104', level: 1 });
    expect(screen.getByRole('link', { name: /Morgan, Mochi, 555-0104 Dog/ }))
      .toHaveAttribute('href', '/preview/pets/sample-pet');
    expect(screen.getByRole('link', { name: /Morgan, Juniper, 555-0104 Cat/ }))
      .toHaveAttribute('href', '/preview/pets/sample-cat');
    await user.click(screen.getByRole('link', { name: 'Add pet' }));
    expect(await screen.findByLabelText(/^Owner/)).toHaveValue('sample-owner');
    expect(screen.getByRole('button', { name: 'Save record' })).toBeDisabled();
  });

  it.each([
    ['/preview/owners', 'Mochi', 'View Morgan, Alex, 555-0104'],
    ['/preview/pets', 'Alex', 'View Morgan, Mochi, 555-0104'],
    ['/preview/pets', '555-0104', 'View Morgan, Mochi, 555-0104'],
  ])('searches loaded relationship data at %s for %s', async (path, query, link) => {
    const user = userEvent.setup();
    render(<TestApp path={path} user={null} />);
    await screen.findByRole('heading', { name: /^Search pet (owners|records)$/ });
    expect(screen.queryByRole('link', { name: link })).not.toBeInTheDocument();
    await user.type(screen.getByRole('searchbox'), query);
    expect(await screen.findByRole('link', { name: link })).toBeInTheDocument();
  });

  it('joins dashboard owners by ID for phone and name lookup without denormalized pet fields', async () => {
    const user = userEvent.setup();
    vi.spyOn(recordsApi, 'dashboard').mockResolvedValue({
      patients: [{ id: 90, name: 'Buddy', owner_id: 19 }],
      owners: [{ id: 19, first_name: 'John', last_name: 'Smith', phone: '269-555-1234' }],
    });
    render(<TestApp />);
    await screen.findByText('Search for a patient or owner');
    expect(screen.queryByRole('link', { name: /^Smith, Buddy, 269-555-1234/ })).not.toBeInTheDocument();
    await user.type(screen.getByRole('searchbox'), '269-555-1234');
    expect(await screen.findByRole('link', { name: /^Smith, Buddy, 269-555-1234/ })).toHaveAttribute('href', '/pets/90');
    expect(screen.getByRole('link', { name: /Smith, John, 269-555-1234/ })).toHaveAttribute('href', '/owners/19');
  });

  it('shows a legacy name intact when editing, with separate fields left empty', async () => {
    vi.spyOn(recordsApi, 'owner').mockResolvedValue({ id: 19, name: 'Mary Ann Smith', permissions: { update: true } });
    vi.spyOn(recordsApi, 'options').mockResolvedValue({ clinics: [{ id: 1, name: 'Fictional clinic' }] });
    render(<TestApp path="/owners/19/edit" />);
    await screen.findByText(/Existing owner name: Mary Ann Smith/);
    expect(await screen.findByLabelText(/First name/)).toHaveValue('');
    expect(screen.getByLabelText(/Last name/)).toHaveValue('');
  });
});

describe('dog adoption and photograph handling', () => {
  const fields = formDefinitions.pet.fields;
  it('keeps recorded adoption boolean and preserves unknown values on edit', () => {
    expect(initialValues(formDefinitions.pet, new URLSearchParams()).adopted).toBe(false);
    for (const species of ['Dog', 'dog', 'DOG', ' dOg ']) {
      for (const adopted of [true, false]) {
        const values = editValues({ species, adopted }, fields);
        expect(values.adopted).toBe(adopted);
        expect(validate(fields, values).adopted).toBeUndefined();
        expect(normalizeValues(values, fields).adopted).toBe(adopted);
      }
    }
    expect(editValues({ species: 'dog' }, fields).adopted).toBeNull();
    expect(editValues({ species: 'dog', adopted: null }, fields).adopted).toBeNull();
    expect(editValues({ species: 'Cat', adopted: true }, fields).adopted).toBe(false);
    expect(normalizeValues({ species: 'Cat', adopted: true }, fields).adopted).toBe(false);
    expect(normalizeValues({ species: 'Dog', adopted: false }, fields).adopted).toBe(false);
    expect(validate(fields, { species: 'Dog', adopted: 'false' }).adopted).toBeDefined();
  });

  it('shows a checkbox only for dogs and clears it when changing species', async () => {
    const user = userEvent.setup();
    render(<TestApp path="/preview/pets/new" user={null} />);
    const species = await screen.findByLabelText(/^Species/);
    await screen.findByRole('option', { name: 'Dog' });
    expect(screen.queryByRole('checkbox', { name: 'Adopted' })).not.toBeInTheDocument();
    await user.selectOptions(species, 'Dog');
    await user.click(screen.getByRole('checkbox', { name: 'Adopted' }));
    expect(screen.getByRole('checkbox', { name: 'Adopted' })).toBeChecked();
    await user.selectOptions(species, 'Cat');
    expect(screen.queryByRole('checkbox', { name: 'Adopted' })).not.toBeInTheDocument();
    await user.selectOptions(species, 'Dog');
    expect(screen.getByRole('checkbox', { name: 'Adopted' })).not.toBeChecked();
    expect(screen.getByRole('button', { name: 'Save record' })).toBeDisabled();
    expect(integrated.owners).toBe(true);
    expect(integrated.pets).toBe(true);
  });

  it('loads an existing adopted dog into the checkbox', async () => {
    render(<TestApp path="/preview/pets/sample-pet/edit" user={null} />);
    expect(await screen.findByRole('checkbox', { name: 'Adopted' })).toBeChecked();
  });

  it.each([
    [undefined, 'Not recorded'], [null, 'Not recorded'], [true, 'Yes'], [false, 'No'],
  ])('displays dog adoption %s as %s', async (adopted, expected) => {
    vi.spyOn(recordsApi, 'pet').mockResolvedValue({ id: 90, name: 'Buddy', species: 'dog', adopted });
    render(<TestApp path="/pets/90" />);
    const label = await screen.findByText('Adopted', { selector: 'dt' });
    expect(label.nextElementSibling).toHaveTextContent(expected);
  });

  it('keeps the top photo placeholder and hides adoption for cats', async () => {
    render(<TestApp path="/preview/pets/sample-cat" user={null} />);
    await screen.findByRole('heading', { name: /Juniper/, level: 1 });
    expect(screen.getByRole('img', { name: 'Pet photograph unavailable' }).closest('.patient-summary'))
      .toBeInTheDocument();
    expect(screen.queryByText('Adopted')).not.toBeInTheDocument();
  });

  it('replaces a failed photograph with the existing icon', async () => {
    vi.spyOn(recordsApi, 'pet').mockResolvedValue({ id: 90, name: 'Buddy', photo_url: '/missing-photo.png' });
    render(<TestApp path="/pets/90" />);
    const image = await screen.findByRole('img', { name: 'Buddy, patient photograph' });
    fireEvent.error(image);
    expect(screen.getByRole('img', { name: 'Pet photograph unavailable' })).toBeInTheDocument();
    expect(screen.queryByRole('img', { name: 'Buddy, patient photograph' })).not.toBeInTheDocument();
  });

  it.each(['//example.test/pet.png', '/\\example.test/pet.png', 'javascript:alert(1)', 'https://example.test/pet.png'])(
    'rejects unsafe photo URL %s', async (photo_url) => {
      vi.spyOn(recordsApi, 'pet').mockResolvedValue({ id: 90, name: 'Buddy', photo_url });
      render(<TestApp path="/pets/90" />);
      await screen.findByRole('heading', { name: /Buddy/, level: 1 });
      expect(document.querySelector('.pet-photo img')).toBeNull();
    },
  );
});

describe('pet owner dashboard', () => {
  const owner = { id: 7, name: 'Robin Example', role: 'pet_owner', clinic_name: null, owner_id: 44 };
  // What the server sends a pet owner (access.permissions): read their own records, no clinics, no edits.
  const ownerPermissions = { dashboard_read: true, owners_read: true, pets_read: true, visits_read: true, medications_read: true, clinics_read: false };
  const ownRecord = {
    id: 44, first_name: 'Robin', last_name: 'Example', phone: '+12695550142', email: 'robin@example.test',
    address: '1 Fictional Way', emergency_contact_name: 'Kit Example', emergency_contact_phone: '',
    permissions: { update: true, edit: true, archive: false }, pets: [],
  };
  beforeEach(() => {
    vi.spyOn(recordsApi, 'owner').mockResolvedValue(ownRecord);
  });

  it('shows only the owner\'s pets as cards that open the pet record, and their upcoming visits', async () => {
    const user = userEvent.setup();
    vi.spyOn(recordsApi, 'dashboard').mockResolvedValue({
      patients: [
        { id: 31, name: 'Juniper', species: 'dog', species_label: 'Dog', breed: 'Beagle', age_label: '6 years', sex_label: 'Female', photo_url: '/api/frontend/pets/31/photo/?v=ab12cd34' },
        { id: 32, name: 'Pip', species: 'cat', species_label: 'Cat', breed: '', age_label: 'About 4 years', sex_label: 'Unknown', photo_url: null },
      ],
      owners: [],
      upcoming_visits: [{ id: 501, pet_name: 'Juniper', occurred_at: '2027-01-08T13:00:00Z', status_label: 'Scheduled', clinician_name: 'Elena Marsh', clinic_name: 'Lakeside Clinic' }],
      upcoming_visit_count: 1,
    });
    const pet = vi.spyOn(recordsApi, 'pet').mockResolvedValue({ id: 31, name: 'Juniper', visits: [], medications: [] });
    render(<TestApp user={owner} permissions={ownerPermissions} />);
    expect(await screen.findByRole('heading', { name: 'Welcome, Robin Example', level: 1 })).toBeInTheDocument();
    expect(await screen.findByText('Care for the whole family, Juniper and Pip')).toBeInTheDocument();
    const myPets = screen.getByRole('heading', { name: 'My Pets' }).closest('section');
    expect(within(myPets).getByRole('link', { name: /All Records/ })).toHaveAttribute('href', '/pets');
    const cards = within(myPets).getAllByRole('link').filter((link) => link.classList.contains('owner-pet-card'));
    expect(cards.map((card) => card.getAttribute('href'))).toEqual(['/pets/31', '/pets/32']);
    expect(cards[0]).toHaveTextContent('Juniper');
    expect(cards[0]).toHaveTextContent('Dog · Beagle');
    expect(cards[0]).toHaveTextContent('6 years · Female');
    expect(cards[0].querySelector('img')).toHaveAttribute('src', '/api/frontend/pets/31/photo/?v=ab12cd34');
    expect(cards[1]).toHaveTextContent('About 4 years');
    expect(cards[1]).not.toHaveTextContent('Unknown');
    expect(cards[1].querySelector('img')).toBeNull();
    const visits = screen.getByRole('heading', { name: 'Upcoming Visits' }).closest('section');
    expect(within(visits).getByRole('link', { name: /Juniper/ })).toHaveAttribute('href', '/visits/501');
    expect(within(visits).getByText('Elena Marsh · Lakeside Clinic')).toBeInTheDocument();
    expect(within(myPets).queryByRole('searchbox')).toBeNull();
    expect(screen.queryByText('Current patients')).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /Patients of all species/ })).toBeInTheDocument();
    const info = screen.getByRole('heading', { name: 'My Information' }).closest('section');
    expect(await within(info).findByText('Robin Example')).toBeInTheDocument();
    expect(within(info).getByText('+1 (269) 555-0142')).toBeInTheDocument();
    expect(within(info).getByText('1 Fictional Way')).toBeInTheDocument();
    expect(within(info).getByText('Kit Example')).toBeInTheDocument();
    expect(within(info).getByRole('link', { name: 'Edit' })).toHaveAttribute('href', '/owners/44/edit');
    expect(recordsApi.owner).toHaveBeenCalledWith(44);
    expect(menuLabels()).toEqual(['Dashboard', 'My Account', 'Pet Records', 'Visits']);
    const nav = within(screen.getByRole('navigation', { name: 'Main navigation' }));
    expect(nav.getByRole('link', { name: 'My Account' })).toHaveAttribute('href', '/owners/44');
    await user.click(cards[0]);
    expect(await screen.findByRole('heading', { name: /Juniper/, level: 1 })).toBeInTheDocument();
    expect(pet).toHaveBeenCalledWith('31');
  });

  it('lists the owner\'s pet records at once, without typing first', async () => {
    vi.spyOn(recordsApi, 'pets').mockResolvedValue([
      { id: 31, name: 'Juniper', owner_last_name: 'Example', owner_first_name: 'Robin', owner_phone: '+12695550142' },
    ]);
    render(<TestApp path="/pets" user={owner} permissions={ownerPermissions} />);
    expect(await screen.findByRole('link', { name: /View Example, Juniper/ })).toHaveAttribute('href', '/pets/31');
    expect(screen.queryByText(/Type a pet name/)).not.toBeInTheDocument();
  });

  it('opens the owner\'s Visits tab with the 5 latest, and typing a pet name shows all of its visits', async () => {
    const user = userEvent.setup();
    const visit = (id, pet_name) => ({ id, pet_name, occurred_at: `2026-0${(id % 9) + 1}-01T10:00:00Z`, status: 'completed' });
    vi.spyOn(recordsApi, 'visits').mockResolvedValue([
      visit(1, 'Kona'), visit(2, 'Gracie'), visit(3, 'Kona'), visit(4, 'Gracie'), visit(5, 'Kona'), visit(6, 'Gracie'), visit(7, 'Kona'),
    ]);
    render(<TestApp path="/visits" user={owner} permissions={ownerPermissions} />);
    await screen.findByText('Showing the 5 latest of 7 visits. Type a pet\'s name to see all of its visits.');
    expect(screen.getAllByRole('link', { name: /^View / })).toHaveLength(5);
    await user.type(screen.getByRole('searchbox'), 'kona');
    expect(screen.getAllByRole('link', { name: /^View Kona/ })).toHaveLength(4);
    expect(screen.queryByRole('link', { name: /^View Gracie/ })).not.toBeInTheDocument();
    expect(screen.queryByText(/Showing the 5 latest/)).not.toBeInTheDocument();
  });

  it('lets the owner edit their own contact details, without the clinic\'s notes', async () => {
    const user = userEvent.setup();
    recordsApi.owner.mockResolvedValue({ ...ownRecord, notes: 'Clinic note.' });
    vi.spyOn(recordsApi, 'options').mockResolvedValue({});
    const save = vi.spyOn(recordsApi, 'saveOwner').mockResolvedValue({ id: 44 });
    render(<TestApp path="/owners/44" user={owner} permissions={ownerPermissions} />);
    await user.click(await screen.findByRole('link', { name: 'Edit my details' }));
    expect(await screen.findByRole('heading', { name: 'Edit my account', level: 1 })).toBeInTheDocument();
    await screen.findByDisplayValue('1 Fictional Way');
    expect(screen.queryByRole('textbox', { name: /Owner notes/ })).not.toBeInTheDocument();
    const address = screen.getByRole('textbox', { name: /Address/ });
    await user.clear(address);
    await user.type(address, '2 Fictional Way');
    await user.click(screen.getByRole('button', { name: 'Save record' }));
    await waitFor(() => expect(save).toHaveBeenCalled());
    expect(save.mock.calls[0][0]).toMatchObject({ address: '2 Fictional Way' });
    expect(save.mock.calls[0][0]).not.toHaveProperty('notes');
  });

  it('explains when no pets are on the account', async () => {
    vi.spyOn(recordsApi, 'dashboard').mockResolvedValue({ patients: [], owners: [], upcoming_visits: [] });
    render(<TestApp user={owner} permissions={ownerPermissions} />);
    expect(await screen.findByRole('heading', { name: 'No pets on your account yet' })).toBeInTheDocument();
    expect(screen.queryByText(/Care for the whole family/)).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'No upcoming visits' })).toBeInTheDocument();
  });
});

describe('pet photo upload (ADR-0048)', () => {
  const photo = () => new File(['fictional'], 'biscuit.jpg', { type: 'image/jpeg' });

  it('adds, then removes a photo after a confirmation, reloading the pet each time', async () => {
    const user = userEvent.setup();
    const load = vi.spyOn(recordsApi, 'pet')
      .mockResolvedValueOnce({ id: 90, name: 'Buddy', photo_url: null, can_change_photo: true })
      .mockResolvedValueOnce({ id: 90, name: 'Buddy', photo_url: '/api/frontend/pets/90/photo/?v=abc', can_change_photo: true })
      .mockResolvedValueOnce({ id: 90, name: 'Buddy', photo_url: null, can_change_photo: true });
    const upload = vi.spyOn(recordsApi, 'uploadPetPhoto').mockResolvedValue({ id: 90 });
    const remove = vi.spyOn(recordsApi, 'removePetPhoto').mockResolvedValue({ id: 90 });
    render(<TestApp path="/pets/90" />);
    await screen.findByRole('button', { name: 'Add photo' });
    const file = photo();
    await user.upload(screen.getByLabelText('Choose a photo of Buddy'), file);
    expect(upload).toHaveBeenCalledWith(90, file);
    expect(await screen.findByRole('img', { name: 'Buddy, patient photograph' }))
      .toHaveAttribute('src', '/api/frontend/pets/90/photo/?v=abc');
    await user.click(screen.getByRole('button', { name: 'Remove' }));
    expect(remove).not.toHaveBeenCalled();
    await user.click(screen.getByRole('button', { name: 'Yes' }));
    expect(remove).toHaveBeenCalledWith(90);
    expect(await screen.findByRole('button', { name: 'Add photo' })).toBeInTheDocument();
    expect(load).toHaveBeenCalledTimes(3);
  });

  it('shows the server message when a photo is refused', async () => {
    const user = userEvent.setup();
    vi.spyOn(recordsApi, 'pet').mockResolvedValue({ id: 90, name: 'Buddy', photo_url: null, can_change_photo: true });
    const refused = Object.assign(new Error('Check the photo.'), { errors: { photo: [{ message: 'Choose a photo of 10 MB or less.' }] } });
    vi.spyOn(recordsApi, 'uploadPetPhoto').mockRejectedValue(refused);
    render(<TestApp path="/pets/90" />);
    await user.upload(await screen.findByLabelText('Choose a photo of Buddy'), photo());
    expect(await screen.findByRole('alert')).toHaveTextContent('Choose a photo of 10 MB or less.');
  });

  it('opens the photo enlarged and closes it with Escape, Close or a click outside', async () => {
    const user = userEvent.setup();
    vi.spyOn(recordsApi, 'pet').mockResolvedValue({ id: 90, name: 'Buddy', photo_url: '/api/frontend/pets/90/photo/?v=abc', can_change_photo: false });
    render(<TestApp path="/pets/90" />);
    const opener = await screen.findByRole('button', { name: /Buddy, patient photograph/ });
    await user.click(opener);
    const viewer = screen.getByRole('dialog', { name: 'Buddy, enlarged photo' });
    expect(within(viewer).getByRole('img', { name: 'Buddy, enlarged patient photograph' }))
      .toHaveAttribute('src', '/api/frontend/pets/90/photo/?v=abc');
    expect(within(viewer).getByRole('button', { name: 'Close' })).toHaveFocus();
    await user.click(within(viewer).getByRole('img'));
    expect(screen.getByRole('dialog')).toBeInTheDocument(); // clicking the photo itself keeps it open
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(opener).toHaveFocus();
    await user.click(opener);
    await user.click(screen.getByRole('button', { name: 'Close' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    await user.click(opener);
    await user.click(screen.getByRole('dialog'));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('offers no photo buttons to someone who cannot change the photo', async () => {
    vi.spyOn(recordsApi, 'pet').mockResolvedValue({ id: 90, name: 'Buddy', photo_url: '/api/frontend/pets/90/photo/?v=abc', can_change_photo: false });
    render(<TestApp path="/pets/90" />);
    await screen.findByRole('img', { name: 'Buddy, patient photograph' });
    expect(screen.queryByRole('button', { name: /^(Add photo|Change photo|Remove)$/ })).not.toBeInTheDocument();
  });
});

describe('browser navigation preferences', () => {
  it('uses defaults, reorders by drag without navigating, and restores after remount', async () => {
    const view = render(<TestApp path="/preview/" user={null} />);
    expect(menuLabels()).toEqual(defaultOrder);
    dragMenuItem('Pet Records', 'Dashboard');
    expect(menuLabels()[0]).toBe('Pet Records');
    expect(JSON.parse(localStorage.getItem(previewKey))).toEqual(['pets', 'dashboard', 'owners', 'visits', 'clinics']);
    await screen.findByRole('heading', { name: 'Dashboard', level: 1 });
    view.unmount();
    render(<TestApp path="/preview/" user={null} />);
    expect(menuLabels()[0]).toBe('Pet Records');
  });

  it('keeps saved drag order separate for each user and for preview', async () => {
    const view = render(<TestApp />);
    dragMenuItem('Pet Records', 'Pet Owners');
    expect(menuLabels()).toEqual(['Dashboard', 'Pet Records', 'Pet Owners', 'Visits', 'Veterinary Clinics']);
    expect(JSON.parse(localStorage.getItem('vert:navigation:user:1'))[1]).toBe('pets');
    expect(screen.getByRole('link', { name: 'Account', exact: true }).closest('nav')).toBeNull();
    expect(screen.queryByRole('link', { name: 'Audit history' })).not.toBeInTheDocument();
    view.rerender(<TestApp user={{ id: 2, name: 'Other provider' }} permissions={{ audit_read: true }} />);
    expect(menuLabels()).toEqual(defaultOrder);
    expect(screen.getByRole('link', { name: 'Audit history' })).toHaveAttribute('href', '/audit');
    dragMenuItem('Visits', 'Pet Records');
    expect(JSON.parse(localStorage.getItem('vert:navigation:user:2'))[2]).toBe('visits');
    view.rerender(<TestApp />);
    expect(menuLabels()[1]).toBe('Pet Records');
    view.unmount();
    render(<TestApp path="/preview/" user={null} />);
    expect(menuLabels()).toEqual(defaultOrder);
    await screen.findByRole('heading', { name: 'Dashboard', level: 1 });
  });

  it.each(['invalid json', '{}', '["removed","pets","pets"]'])(
    'handles invalid, removed, duplicate and newly added IDs: %s', async (saved) => {
      localStorage.setItem(previewKey, saved);
      render(<TestApp path="/preview/" user={null} />);
      const expected = saved.startsWith('[')
        ? ['Pet Records', 'Dashboard', 'Pet Owners', 'Visits', 'Veterinary Clinics'] : defaultOrder;
      expect(menuLabels()).toEqual(expected);
      await screen.findByRole('heading', { name: 'Dashboard', level: 1 });
    },
  );

  it('keeps reordering usable if browser storage is blocked', async () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('Blocked'); });
    render(<TestApp path="/preview/" user={null} />);
    dragMenuItem('Pet Records', 'Pet Owners');
    expect(menuLabels()[1]).toBe('Pet Records');
    expect(screen.getByText(/Browser storage is unavailable/)).toBeInTheDocument();
    await screen.findByRole('heading', { name: 'Dashboard', level: 1 });
  });
});
