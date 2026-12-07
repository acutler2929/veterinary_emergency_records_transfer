import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { AuthContext } from '../context/AuthContext';
import { WorkspaceContext } from '../context/WorkspaceContext';
import RecordForm from '../forms/RecordForm';

function setup(api, {
  kind = 'owner',
  id,
  permissions = { [`${kind}s_create`]: true },
  preview = false,
} = {}) {
  const collection = `${kind}s`;
  const workspaceApi = { options: async () => ({}), ...api };
  render(
    <MemoryRouter initialEntries={[`/${collection}/${id ? `${id}/edit` : 'new'}`]}>
      <AuthContext.Provider value={{ permissions }}>
        <WorkspaceContext.Provider value={{
          api: workspaceApi, prefix: '', preview, can: (permission) => preview || permissions[permission] === true,
        }}>
          <Routes>
            <Route path={`${collection}/${id ? ':id/edit' : 'new'}`} element={<RecordForm kind={kind} />} />
            <Route path={`${collection}/:id`} element={<p>Saved {kind} detail</p>} />
          </Routes>
        </WorkspaceContext.Provider>
      </AuthContext.Provider>
    </MemoryRouter>,
  );
}

describe('record save confirmation', () => {
  it('opens edit fields only after a delayed record has populated the draft', async () => {
    const user = userEvent.setup();
    let finishLoad;
    const pendingOwner = new Promise((resolve) => { finishLoad = resolve; });
    const saveOwner = vi.fn().mockResolvedValue({ id: 42 });
    setup({ owner: () => pendingOwner, saveOwner }, { id: 42 });

    expect(screen.queryByLabelText(/^Emergency contact name/)).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Save record' })).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Check form' })).toBeDisabled();
    expect(saveOwner).not.toHaveBeenCalled();

    const version = '2026-12-03T15:00:00.123456Z';
    await act(async () => finishLoad({
      id: 42, first_name: 'Jamie', last_name: 'Smith', emergency_contact_name: 'Original contact',
      permissions: { update: true }, updated_at: version,
    }));
    const contact = await screen.findByLabelText(/^Emergency contact name/);
    expect(contact).toHaveValue('Original contact');
    await user.clear(contact);
    await user.type(contact, 'New contact');
    await user.click(screen.getByRole('button', { name: 'Save record' }));

    expect(await screen.findByText('Saved owner detail')).toBeInTheDocument();
    expect(saveOwner).toHaveBeenCalledWith(expect.objectContaining({
      first_name: 'Jamie', emergency_contact_name: 'New contact', updated_at: version,
    }), '42');
  });

  it('navigates only after an actual saved-record response from the service', async () => {
    const user = userEvent.setup();
    const saveOwner = vi.fn().mockResolvedValue({ id: 42 });
    setup({ saveOwner });
    await user.type(screen.getByLabelText(/First name/), 'Jamie');
    await user.type(screen.getByLabelText(/Last name/), 'Smith');
    await user.click(screen.getByRole('button', { name: 'Save record' }));
    expect(await screen.findByText('Saved owner detail')).toBeInTheDocument();
    expect(saveOwner).toHaveBeenCalledWith(
      expect.objectContaining({ first_name: 'Jamie', last_name: 'Smith', email: null }),
      undefined,
    );
  });
  it('preserves input on a server field error and does not navigate', async () => {
    const user = userEvent.setup();
    const error = new Error('Validation failed');
    error.errors = { email: ['Email could not be accepted.'] };
    setup({ saveOwner: vi.fn().mockRejectedValue(error) });
    await user.type(screen.getByLabelText(/First name/), 'Jamie');
    await user.type(screen.getByLabelText(/Last name/), 'Smith');
    await user.click(screen.getByRole('button', { name: 'Save record' }));
    expect(
      await screen.findByText('Email could not be accepted.'),
    ).toBeInTheDocument();
    expect(screen.getByLabelText(/First name/)).toHaveValue('Jamie');
    expect(screen.queryByText('Saved owner detail')).not.toBeInTheDocument();
  });
  it('rejects an unconfirmed response', async () => {
    const user = userEvent.setup();
    setup({ saveOwner: vi.fn().mockResolvedValue({}) });
    await user.type(screen.getByLabelText(/First name/), 'Jamie');
    await user.type(screen.getByLabelText(/Last name/), 'Smith');
    await user.click(screen.getByRole('button', { name: 'Save record' }));
    expect(
      await screen.findByText(/No save was confirmed/),
    ).toBeInTheDocument();
  });
  it('denies saves even when integrated if permission is missing', async () => {
    const saveOwner = vi.fn();
    setup({ saveOwner }, { permissions: {} });
    expect(
      await screen.findByRole('button', { name: 'Save record' }),
    ).toBeDisabled();
    expect(saveOwner).not.toHaveBeenCalled();
  });
});


describe('record relationships and historical values', () => {
  const visitAssignment = {
    clinic_id: 2,
    clinic_name: 'Test clinic',
    clinician_id: 5,
    clinician_name: 'Test clinician',
  };
  const visitPets = [
    { id: 11, name: 'Pepper', owner_id: 101, owner_last_name: 'Smith', microchip_id: 'FICT0001' },
    { id: 12, name: 'Fern', owner_id: 102, owner_last_name: 'Rivera', microchip_id: 'FICT0002' },
  ];
  const visitOptions = {
    pets: visitPets,
    visit_assignment: visitAssignment,
    clinicians: [
      { id: 5, name: 'Test clinician', clinic_id: 2 },
      { id: 6, name: 'Second vet', clinic_id: 2 },
      { id: 7, name: 'Other clinic vet', clinic_id: 3 },
    ],
    visit_statuses: [{ value: 'completed', label: 'Completed' }],
  };

  it.each([
    ['MR1', 'pEpPeR'],
    ['MR2', '  pepper  '],
  ])('%s preserves pet matches for an equivalent query', async (_id, followUp) => {
    const user = userEvent.setup();
    setup({ options: async () => visitOptions }, { kind: 'visit' });
    const pet = await screen.findByRole('combobox', { name: 'Pet' });
    const matches = async (query) => {
      await user.clear(pet);
      await user.type(pet, query);
      const list = await screen.findByRole('listbox', { name: 'Pets' });
      return within(list).getAllByRole('option').map((option) => option.textContent);
    };
    const source = await matches('pepper');
    expect(source).toHaveLength(1);
    expect(source[0]).toContain('Pepper');
    expect(await matches(followUp)).toEqual(source);
  });

  it('saves only a selected pet and a vet from the assigned clinic, which is read-only', async () => {
    const user = userEvent.setup();
    const saveVisit = vi.fn().mockResolvedValue({ id: 42 });
    setup({
      options: async () => visitOptions,
      saveVisit,
    }, { kind: 'visit' });

    const pet = await screen.findByRole('combobox', { name: 'Pet' });
    const clinic = screen.getByRole('textbox', { name: 'Clinic' });
    const clinician = screen.getByRole('combobox', { name: /^Clinician/ });
    expect(clinic).toHaveValue('Test clinic');
    expect(clinic).toHaveAttribute('readonly');
    await waitFor(() => expect(clinician).toHaveValue('5'));
    const vets = within(clinician).getAllByRole('option').map((option) => option.textContent);
    expect(vets).toContain('Second vet');
    expect(vets).not.toContain('Other clinic vet');
    await user.selectOptions(clinician, '6');
    await user.type(pet, '101');
    await user.click(await screen.findByRole('option', { name: /Pepper/ }));
    await user.clear(pet);
    await user.type(pet, 'Unlisted patient');
    expect(await screen.findByText('No pets found')).toBeVisible();
    await user.type(screen.getByLabelText(/^Visit reason/), 'Routine examination');
    await user.type(screen.getByLabelText(/^Visit date and time/), '2026-12-02T10:00');
    await user.selectOptions(screen.getByLabelText(/^Visit status/), 'completed');
    const save = screen.getByRole('button', { name: 'Save record' });
    await user.click(save);
    expect(saveVisit).not.toHaveBeenCalled();

    await user.clear(pet);
    await user.type(pet, 'FICT0002');
    await user.click(await screen.findByRole('option', { name: /Fern/ }));
    await user.click(save);

    expect(await screen.findByText('Saved visit detail')).toBeInTheDocument();
    expect(saveVisit).toHaveBeenCalledWith(expect.objectContaining({ pet_id: '12' }), undefined);
    expect(saveVisit.mock.calls[0][0]).not.toHaveProperty('clinic_id');
    expect(saveVisit.mock.calls[0][0].clinician_id).toBe('6');
  });

  it('blocks visit creation when the authenticated assignment is unavailable', async () => {
    const saveVisit = vi.fn();
    setup({
      options: async () => ({ ...visitOptions, visit_assignment: null }),
      saveVisit,
    }, { kind: 'visit' });
    await screen.findByRole('combobox', { name: 'Pet' });
    expect(screen.getByRole('button', { name: 'Save record' })).toBeDisabled();
    expect(saveVisit).not.toHaveBeenCalled();
  });

  it('MR5 swaps sex-specific status choices and keeps shared choices', async () => {
    const user = userEvent.setup();
    const choices = (values) => values.map((label) => ({ value: label.toLowerCase(), label }));
    setup({ options: async () => ({
      sex: choices(['Male', 'Female', 'Unknown']),
      reproductive_statuses: choices(['Intact', 'Neutered', 'Spayed', 'Unknown']),
    }) }, { kind: 'pet' });
    const sex = await screen.findByRole('combobox', { name: 'Sex' });
    const reproductive = screen.getByRole('combobox', { name: 'Reproductive status' });
    const available = () => within(reproductive).getAllByRole('option')
      .filter((option) => option.value).map((option) => option.textContent);

    expect(available()).toEqual(['Intact', 'Unknown']);
    await user.selectOptions(sex, 'male');
    const male = available();
    expect(male).toEqual(['Intact', 'Neutered', 'Unknown']);
    await user.selectOptions(reproductive, 'neutered');
    await user.selectOptions(sex, 'female');
    const female = available();
    expect(female.filter((choice) => !male.includes(choice))).toEqual(['Spayed']);
    expect(male.filter((choice) => !female.includes(choice))).toEqual(['Neutered']);
    expect(female.filter((choice) => male.includes(choice))).toEqual(['Intact', 'Unknown']);
    expect(reproductive).toHaveValue('');
    await user.selectOptions(reproductive, 'intact');
    await user.selectOptions(sex, 'unknown');
    expect(available()).toEqual(['Intact', 'Unknown']);
    expect(reproductive).toHaveValue('intact');
  });

  it('requires a clinic when a global administrator can choose multiple clinics', async () => {
    const user = userEvent.setup();
    const saveOwner = vi.fn().mockResolvedValue({ id: 42 });
    setup({
      options: async () => ({ clinics: [{ id: 1, name: 'First clinic' }, { id: 2, name: 'Second clinic' }] }),
      saveOwner,
    }, { permissions: { owners_create: true, clinics_edit: true } });

    const clinic = await screen.findByRole('combobox', { name: 'Clinic' });
    await user.type(screen.getByLabelText(/First name/), 'Jamie');
    await user.type(screen.getByLabelText(/Last name/), 'Smith');
    const saveButton = screen.getByRole('button', { name: 'Save record' });
    await user.click(saveButton);
    expect(await screen.findByText('Choose the clinic responsible for this owner.')).toBeInTheDocument();
    expect(saveOwner).not.toHaveBeenCalled();

    await user.selectOptions(clinic, '2');
    await user.click(saveButton);
    expect(await screen.findByText('Saved owner detail')).toBeInTheDocument();
    expect(saveOwner).toHaveBeenCalledWith(expect.objectContaining({ clinic_id: '2' }), undefined);
  });

  it('preserves an unknown adoption value when editing other pet fields', async () => {
    const user = userEvent.setup();
    const savePet = vi.fn().mockResolvedValue({ id: 42 });
    const storedPet = {
      id: 42,
      name: 'Sample dog',
      species: 'dog',
      owner_id: 101,
      adopted: null,
      permissions: { update: true },
    };
    setup({
      options: async () => ({
        owners: [{ id: 101, first_name: 'Jamie', last_name: 'Smith' }],
        species: [{ value: 'dog', label: 'Dog' }],
      }),
      pet: async () => storedPet,
      savePet,
    }, { kind: 'pet', id: 42 });

    await screen.findByDisplayValue(storedPet.name);
    await user.type(screen.getByRole('textbox', { name: 'Medical notes' }), 'Fictional notes');
    await user.click(screen.getByRole('button', { name: 'Save record' }));
    expect(await screen.findByText('Saved pet detail')).toBeInTheDocument();
    expect(savePet).toHaveBeenCalledWith(
      expect.objectContaining({ adopted: null, notes: 'Fictional notes' }),
      '42',
    );
  });

  it('saves the pet first, then uploads a chosen photo for it', async () => {
    const user = userEvent.setup();
    const calls = [];
    const savePet = vi.fn().mockImplementation(async () => { calls.push('save'); return { id: 42 }; });
    const uploadPetPhoto = vi.fn().mockImplementation(async () => { calls.push('photo'); return { id: 42 }; });
    setup({
      options: async () => ({ owners: [{ id: 101, first_name: 'Jamie', last_name: 'Smith' }] }),
      pet: async () => ({ id: 42, name: 'Sample dog', species: 'dog', owner_id: 101, permissions: { update: true } }),
      savePet,
      uploadPetPhoto,
    }, { kind: 'pet', id: 42 });

    await screen.findByDisplayValue('Sample dog');
    const file = new File(['fictional'], 'dog.jpg', { type: 'image/jpeg' });
    await user.upload(screen.getByLabelText(/Pet photograph/), file);
    await user.click(screen.getByRole('button', { name: 'Save record' }));
    expect(await screen.findByText('Saved pet detail')).toBeInTheDocument();
    expect(savePet.mock.calls[0][0]).not.toHaveProperty('photo');
    expect(uploadPetPhoto).toHaveBeenCalledWith(42, file);
    expect(calls).toEqual(['save', 'photo']);
  });
});

describe('medication name selection', () => {
  const options = async () => ({
    pets: [{ id: 101, name: 'Sample pet' }],
    visits: [{ id: 201, pet_id: 101, name: 'Sample visit' }],
    medication_statuses: [{ value: 'active', label: 'Active' }],
  });
  const catalog = [
    {
      id: 'signed-catalog-selection',
      name: 'Sample veterinary product',
      active_ingredient: 'Sample ingredient',
      catalog_source: 'openfda',
      clinical_attention: 'NOT_REVIEWED',
    },
    { id: 'other-lookup-selection', name: 'Other veterinary product', clinical_attention: 'NOT_REVIEWED' },
  ];
  const searchMedications = async (query) => {
    const term = query.toLowerCase();
    return catalog.filter(({ name, active_ingredient }) =>
      [name, active_ingredient].some((field) => field?.toLowerCase().includes(term)));
  };
  async function fillMedicationDetails(user) {
    await screen.findByRole('option', { name: 'Active' });
    await user.selectOptions(screen.getByRole('combobox', { name: 'Pet', exact: true }), '101');
    await user.selectOptions(screen.getByRole('combobox', { name: 'Associated visit' }), '201');
    await user.type(screen.getByRole('textbox', { name: 'Dosage / directions' }), 'Fictional test directions');
    await user.selectOptions(screen.getByRole('combobox', { name: 'Medication status' }), 'active');
  }

  it('shows initial dropdown options in the read-only preview', async () => {
    const user = userEvent.setup();
    const saveMedication = vi.fn();
    setup({ options, searchMedications, saveMedication }, { kind: 'medication', preview: true });
    const name = await screen.findByRole('combobox', { name: 'Medication name' });
    expect(screen.queryByRole('img', { name: /not reviewed/i })).not.toBeInTheDocument();
    await user.click(name);
    for (const { name: medication } of catalog) {
      await user.click(await screen.findByRole('option', { name: medication }));
      expect(name).toHaveValue(medication);
      expect(screen.getByRole('img', { name: /not reviewed/i })).toBeInTheDocument();
      expect(name).toHaveAttribute('aria-expanded', 'false');
      await user.click(name);
    }
    expect(screen.getByRole('button', { name: 'Save record' })).toBeDisabled();
    expect(saveMedication).not.toHaveBeenCalled();
  });

  it('passes the signed FDA selection with the name and visit to the save service', async () => {
    const user = userEvent.setup();
    const saveMedication = vi.fn().mockResolvedValue({ id: 42 });
    setup({ options, saveMedication, searchMedications }, { kind: 'medication' });
    await fillMedicationDetails(user);

    const name = screen.getByRole('combobox', { name: 'Medication name' });
    await user.type(name, 'SAMPLE ING');
    const matches = await within(screen.getByRole('listbox')).findAllByRole('option');
    expect(matches.map((option) => option.textContent)).toEqual(['Sample veterinary product']);
    await user.keyboard('{Enter}');
    expect(name).toHaveValue('Sample veterinary product');
    expect(screen.getByRole('img', { name: /not reviewed/i })).toBeInTheDocument();
    await user.clear(name);
    await user.type(name, 'Other');
    expect(await screen.findByRole('option', { name: 'Other veterinary product' })).toBeInTheDocument();
    await user.keyboard('{Escape}');
    expect(name).toHaveValue('Sample veterinary product');
    await user.click(screen.getByRole('button', { name: 'Save record' }));

    expect(await screen.findByText('Saved medication detail')).toBeInTheDocument();
    expect(saveMedication).toHaveBeenCalledWith(
      expect.objectContaining({
        pet_id: '101',
        visit_id: '201',
        name: 'Sample veterinary product',
        catalog_id: 'signed-catalog-selection',
        directions: 'Fictional test directions',
        status: 'active',
      }),
      undefined,
    );
    expect(saveMedication.mock.calls[0][0]).not.toHaveProperty('clinical_attention');
  });

  it('saves a manually entered name during a catalog outage', async () => {
    const user = userEvent.setup();
    const saveMedication = vi.fn().mockResolvedValue({ id: 42 });
    const search = vi.fn((query) => query === 'Sample'
      ? searchMedications(query)
      : Promise.reject(new Error('Catalog unavailable.')));
    setup({ options, saveMedication, searchMedications: search }, { kind: 'medication' });
    await fillMedicationDetails(user);

    const name = screen.getByRole('combobox', { name: 'Medication name' });
    await user.type(name, 'Sample');
    await user.click(await screen.findByRole('option', { name: 'Sample veterinary product' }));
    await user.clear(name);
    await user.type(name, 'Unlisted product');
    expect(await screen.findByText(/catalog unavailable/i)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Save record' }));

    expect(await screen.findByText('Saved medication detail')).toBeInTheDocument();
    expect(saveMedication).toHaveBeenCalledWith(
      expect.objectContaining({ name: 'Unlisted product' }),
      undefined,
    );
    expect(saveMedication.mock.calls[0][0]).not.toHaveProperty('catalog_id');
  });

  it('keeps the saved name and classification on edit without calling the catalog', async () => {
    const user = userEvent.setup();
    const saveMedication = vi.fn().mockResolvedValue({ id: 42 });
    const offlineCatalog = vi.fn().mockRejectedValue(new Error('Catalog unavailable.'));
    const storedRecord = {
      pet_id: 101,
      visit_id: null,
      name: 'Existing prescription',
      directions: 'Existing directions',
      status: 'active',
      clinical_attention: 'ADDITIONAL_REVIEW',
      updated_at: '2026-12-02T15:03:33.024139+00:00',
      permissions: { update: true },
    };
    setup(
      { options, searchMedications: offlineCatalog, medication: async () => storedRecord, saveMedication },
      { kind: 'medication', id: 42 },
    );
    await screen.findByDisplayValue(storedRecord.name);
    expect(screen.getByRole('img', { name: /additional review/i })).toBeInTheDocument();

    await user.type(screen.getByRole('textbox', { name: 'Dosage / directions' }), ' revised');
    await user.click(screen.getByRole('button', { name: 'Save record' }));
    expect(await screen.findByText('Saved medication detail')).toBeInTheDocument();
    expect(saveMedication).toHaveBeenCalledWith(
      expect.objectContaining({
        name: storedRecord.name,
        directions: 'Existing directions revised',
        updated_at: storedRecord.updated_at,
      }),
      '42',
    );
    expect(saveMedication.mock.calls[0][0]).not.toHaveProperty('clinical_attention');
    expect(offlineCatalog).not.toHaveBeenCalled();
  });

  it('shows loading and backend errors and discards late search responses', async () => {
    const user = userEvent.setup();
    let finishSlowSearch;
    const slow = new Promise((resolve) => { finishSlowSearch = resolve; });
    const search = vi.fn((query) => {
      if (query === 'slow') return slow;
      if (query === 'error') return Promise.reject(new Error('Catalog unavailable.'));
      return searchMedications(query);
    });
    setup({ options, searchMedications: search }, { kind: 'medication' });
    const name = screen.getByRole('combobox', { name: 'Medication name' });

    await user.type(name, 'slow');
    expect(screen.getByText('Loading medications…')).toBeInTheDocument();
    await waitFor(() => expect(search).toHaveBeenCalledWith('slow', expect.anything()));
    const previousSignal = search.mock.calls.find(([query]) => query === 'slow')[1].signal;
    await user.clear(name);
    await user.type(name, 'error');
    expect(await screen.findByText(/catalog unavailable/i)).toBeInTheDocument();
    expect(previousSignal.aborted).toBe(true);
    await user.clear(name);
    await user.type(name, 'Other');
    expect(await screen.findByRole('option', { name: 'Other veterinary product' })).toBeInTheDocument();

    // Finish the old request last to check that the newer results stay visible.
    await act(async () => finishSlowSearch([{ id: 'stale-selection', name: 'Stale product' }]));
    expect(screen.getByRole('option', { name: 'Other veterinary product' })).toBeInTheDocument();
    expect(screen.queryByRole('option', { name: 'Stale product' })).not.toBeInTheDocument();
  });
});
