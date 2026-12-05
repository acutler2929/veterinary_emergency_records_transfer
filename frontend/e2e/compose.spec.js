import { randomUUID } from 'node:crypto';
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { expect, test } from '@playwright/test';

const baseURL = process.env.VERT_COMPOSE_BROWSER_URL;
const demoPassword = process.env.VERT_COMPOSE_DEMO_PASSWORD;
const adminPassword = process.env.VERT_COMPOSE_ADMIN_PASSWORD;
const receiptPath = process.env.VERT_COMPOSE_RECEIPT;

test.skip(!baseURL, 'Set VERT_COMPOSE_BROWSER_URL to an isolated Compose stack.');
test.use({ trace: 'off' });
test.setTimeout(120_000);

async function signIn(page, username, password) {
  await page.goto('/login');
  await page.getByLabel(/Username/).fill(username);
  await page.getByLabel(/^Password/).fill(password);
  const response = page.waitForResponse((result) => result.url().endsWith('/api/frontend/login/'));
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  expect((await response).status()).toBe(200);
  await expect(page).toHaveURL(`${baseURL}/`);
}

async function signOut(page) {
  await page.getByRole('button', { name: 'Sign out', exact: true }).click();
  await expect(page).toHaveURL(`${baseURL}/login`);
  expect((await (await page.request.get('/api/frontend/session/')).json()).user).toBeNull();
}

async function save(page, resource) {
  await page.getByRole('button', { name: 'Save record', exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`/${resource}/[0-9]+/?$`));
  return new URL(page.url()).pathname.split('/').filter(Boolean).at(-1);
}

async function archive(page, resource, id, label) {
  await page.goto(`/${resource}/${id}`);
  await page.getByRole('button', { name: `Archive ${label}`, exact: true }).click();
  const response = page.waitForResponse((result) => result.request().method() === 'DELETE');
  await page.getByRole('button', { name: 'Confirm archive' }).click();
  expect((await response).status()).toBe(200);
  expect((await page.request.get(`/api/frontend/${resource}/${id}/`)).status()).toBe(404);
}

test('phone formatting, Backspace, and validation preserve saved domestic and international numbers', async ({ page }) => {
  await signIn(page, 'vert', 'vert');
  await page.goto('/owners/new');
  await page.getByLabel('First name').fill('Fictional');
  await page.getByLabel('Last name').fill(`Phone-${randomUUID().slice(0, 8)}`);
  const phone = page.getByRole('textbox', { name: 'Phone', exact: true });
  const emergency = page.getByRole('textbox', { name: 'Emergency contact phone' });
  await phone.pressSequentially('2695550100');
  await expect(phone).toHaveValue('(269) 555-0100');
  await phone.evaluate((input) => input.setSelectionRange(6, 6));
  await phone.press('Backspace');
  await expect(phone).toHaveValue('(269) 555-0100');
  expect(await phone.evaluate((input) => input.selectionStart)).toBe(4);
  await phone.press('Backspace');
  await expect(phone).toHaveValue('(265) 550-100');

  await phone.fill('26955501009');
  await expect(phone).toHaveValue('26955501009');
  await emergency.pressSequentially('+44 20 7946 0958');
  await expect(emergency).toHaveValue('+44 20 7946 0958');
  const rejected = page.waitForResponse((response) =>
    response.url().endsWith('/api/frontend/owners/') && response.request().method() === 'POST');
  await page.getByRole('button', { name: 'Save record', exact: true }).click();
  expect((await rejected).status()).toBe(400);
  await expect(page.getByText(/Enter a 10-digit US number/)).toBeVisible();
  await expect(phone).toHaveValue('26955501009');

  await phone.fill('2695550100');
  const id = await save(page, 'owners');
  await page.reload();
  await expect(page.getByText('+12695550100', { exact: true })).toBeVisible();
  await expect(page.getByText('+442079460958', { exact: true })).toBeVisible();
  await page.getByRole('link', { name: 'Edit owner', exact: true }).click();
  await expect(phone).toHaveValue('+1 (269) 555-0100');
  await expect(emergency).toHaveValue('+442079460958');
  await emergency.fill('+39 02 123456');
  expect(await save(page, 'owners')).toBe(id);
  const persisted = await page.request.get(`/api/frontend/owners/${id}/`);
  expect(persisted.status()).toBe(200);
  expect(await persisted.json()).toMatchObject({ phone: '+12695550100', emergency_contact_phone: '+3902123456' });
});

test('approved development vet edits clinical records, selects real FDA results and archives records', async ({ page }) => {
  const errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  const suffix = randomUUID().slice(0, 8);
  await signIn(page, 'vert', 'vert');
  await expect(page.getByRole('heading', { name: 'Dashboard', level: 1 })).toBeVisible();
  await page.getByRole('link', { name: 'Account', exact: true }).click();
  await expect(page.getByText('Veterinarian', { exact: true }).last()).toBeVisible();
  await page.getByRole('link', { name: 'Pet Owners', exact: true }).click();
  await page.goto('/owners/new');
  await page.getByLabel('First name').fill('Compose');
  await page.getByLabel('Last name').fill(`Browser-${suffix}`);
  const owner = await save(page, 'owners');
  await page.getByRole('link', { name: 'Edit owner', exact: true }).click();
  await page.getByLabel('Emergency contact name').fill('Fictional review contact');
  expect(await save(page, 'owners')).toBe(owner);
  await page.reload();
  await expect(page.getByText('Fictional review contact', { exact: true })).toBeVisible();
  await page.goto('/owners');
  await page.getByRole('searchbox').fill(suffix);
  await expect(page.getByRole('link', { name: /View Browser-/ })).toHaveAttribute('href', `/owners/${owner}`);

  await page.goto(`/pets/new?owner_id=${owner}`);
  await page.getByLabel(/^Owner\b/).selectOption(owner);
  await page.getByLabel('Pet name').fill(`Compose browser pet ${suffix}`);
  await page.getByLabel('Species').selectOption('dog');
  const pet = await save(page, 'pets');
  await page.getByRole('link', { name: 'Edit pet', exact: true }).click();
  await page.getByLabel('Breed').fill('Browser review breed');
  expect(await save(page, 'pets')).toBe(pet);
  await page.reload();
  await expect(page.getByText('Browser review breed', { exact: true })).toBeVisible();
  await page.goto('/');
  await page.getByRole('searchbox').fill(suffix);
  await expect(page.getByRole('link', { name: /Compose browser pet/ }).first()).toHaveAttribute('href', `/pets/${pet}`);

  const choices = await (await page.request.get('/api/frontend/options/')).json();
  expect(choices.clinics.map((clinic) => clinic.name)).toEqual(['VERT Demo Clinic']);
  await page.goto(`/clinics/${choices.clinics[0].id}`);
  await expect(page.getByRole('heading', { name: 'VERT Demo Clinic', level: 1 })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Edit clinic', exact: true })).toHaveCount(0);

  await page.goto(`/visits/new?pet_id=${pet}`);
  await expect(page.getByRole('combobox', { name: 'Pet', exact: true })).toHaveValue(/Compose browser pet/);
  await expect(page.getByLabel('Clinic', { exact: true })).toHaveValue(choices.visit_assignment.clinic_name);
  await expect(page.getByLabel('Clinician', { exact: true })).toHaveValue(choices.visit_assignment.clinician_name);
  await expect(page.getByLabel('Clinic', { exact: true })).not.toBeEditable();
  await expect(page.getByLabel('Clinician', { exact: true })).not.toBeEditable();
  await page.getByLabel('Entry type').selectOption('checkup');
  await page.getByLabel('Visit date and time').fill('2026-01-05T10:30');
  await page.getByLabel('Visit status').selectOption('completed');
  await page.getByLabel('Presenting concern').fill(`Fictional browser review checkup ${suffix}`);
  const visit = await save(page, 'visits');
  await page.getByRole('link', { name: 'Edit documentation', exact: true }).click();
  await page.getByLabel('Examination findings').fill('Fictional findings edited in Compose');
  expect(await save(page, 'visits')).toBe(visit);
  await page.reload();
  await expect(page.getByText('Fictional findings edited in Compose', { exact: true })).toBeVisible();
  await page.goto('/visits');
  await expect(page.getByRole('link', { name: `View Compose browser pet ${suffix}` })).toHaveAttribute('href', `/visits/${visit}`);

  await page.goto(`/medications/new?pet_id=${pet}`);
  await page.getByLabel('Associated visit').selectOption(visit);
  const initialCatalog = page.waitForResponse((response) => {
    const url = new URL(response.url());
    return url.pathname === '/api/medications/catalog/' && url.searchParams.get('q') === '';
  });
  await page.getByRole('combobox', { name: 'Medication name' }).click();
  const suggestions = await initialCatalog;
  expect(suggestions.status()).toBe(200);
  expect((await suggestions.json()).results.some((item) => item.catalog_source === 'openfda')).toBe(true);
  await expect(page.getByRole('listbox', { name: 'Medications' }).getByRole('option').first()).toBeVisible();
  const catalogResponse = page.waitForResponse((response) => {
    const url = new URL(response.url());
    return url.pathname === '/api/medications/catalog/' && url.searchParams.get('q')?.toLowerCase() === 'carprofen';
  });
  await page.getByRole('combobox', { name: 'Medication name' }).fill('Carprofen');
  const fdaResponse = await catalogResponse;
  expect(fdaResponse.status()).toBe(200);
  const carprofen = (await fdaResponse.json()).results.find((item) => item.catalog_source === 'openfda' && /^carprofen$/i.test(item.name));
  expect(carprofen).toBeDefined();
  await page.getByRole('option', { name: /^Carprofen$/i }).first().click();
  await expect(page.getByRole('img', { name: /not reviewed/i })).toBeVisible();
  await page.getByLabel('Dosage / directions').fill('Fictional entry for browser verification');
  await page.getByLabel('Medication status').selectOption('active');
  const medication = await save(page, 'medications');
  await page.reload();
  await expect(page.getByRole('heading', { name: /^Carprofen$/i, level: 1 })).toBeVisible();
  const stored = await (await page.request.get(`/api/frontend/medications/${medication}/`)).json();
  expect(stored).toMatchObject({ visit_id: Number(visit), catalog_source: 'openfda', clinical_attention: 'NOT_REVIEWED' });

  await page.getByRole('link', { name: 'Edit medication' }).click();
  await page.getByLabel('Medication status').selectOption('inactive');
  expect(await save(page, 'medications')).toBe(medication);
  await page.reload();
  await expect(page.getByText('Inactive', { exact: true })).toBeVisible();

  await page.goto(`/medications/new?pet_id=${pet}`);
  await page.getByRole('combobox', { name: 'Medication name' }).fill(`Manual record ${suffix}`);
  await page.getByLabel('Dosage / directions').fill('Fictional manual entry');
  await page.getByLabel('Medication status').selectOption('active');
  const manual = await save(page, 'medications');
  await archive(page, 'medications', manual, 'medication');

  await page.goto('/owners/new');
  await page.getByLabel('First name').fill('Archive');
  await page.getByLabel('Last name').fill(`Fixture-${suffix}`);
  const archiveOwner = await save(page, 'owners');
  await page.goto(`/pets/new?owner_id=${archiveOwner}`);
  await page.getByLabel('Pet name').fill(`Procedure fixture ${suffix}`);
  await page.getByLabel('Species').selectOption('cat');
  const archivePet = await save(page, 'pets');
  await page.getByRole('link', { name: 'Edit pet', exact: true }).click();
  await page.getByLabel(/^Owner\b/).selectOption(owner);
  expect(await save(page, 'pets')).toBe(archivePet);
  expect((await (await page.request.get(`/api/frontend/pets/${archivePet}/`)).json()).owner_id).toBe(Number(owner));
  await page.goto(`/visits/new?pet_id=${archivePet}`);
  await expect(page.getByRole('combobox', { name: 'Pet', exact: true })).toHaveValue(/Procedure fixture/);
  await page.getByLabel('Entry type').selectOption('procedure');
  await page.getByLabel('Visit date and time').fill('2026-01-06T10:30');
  await page.getByLabel('Visit status').selectOption('completed');
  await page.getByLabel('Presenting concern').fill('Fictional procedure check');
  const archiveVisit = await save(page, 'visits');
  await page.goto(`/pets/${archivePet}`);
  await expect(page.getByRole('link', { name: /Fictional procedure check/ }).first()).toHaveAttribute('href', `/visits/${archiveVisit}`);
  await archive(page, 'visits', archiveVisit, 'visit');
  await archive(page, 'pets', archivePet, 'pet');
  await archive(page, 'owners', archiveOwner, 'owner');
  await signOut(page);
  await page.goto(`/pets/${pet}`);
  await expect(page).toHaveURL(`${baseURL}/login`);
  expect(errors).toEqual([]);
  if (receiptPath) writeFileSync(receiptPath, JSON.stringify({ owner, pet, visit, medication }));
});

test('registration reaches PostgreSQL and Django admin approval unlocks clinic access', async ({ page, browser }) => {
  test.skip(!adminPassword, 'Provision an isolated review superuser before running approval.');
  const email = `browser-${randomUUID()}@example.test`;
  const password = `Review-${randomUUID()}`;
  await page.goto('/register');
  await page.getByLabel('Full name').fill('Compose Enrollment');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel(/Clinic name or identifier/).fill('VERT Demo Clinic');
  await page.getByLabel(/^Password/).fill(password);
  await page.getByLabel('Confirm password').fill(password);
  const submitted = page.waitForResponse((response) => response.url().endsWith('/api/frontend/register/'));
  await page.getByRole('button', { name: /Request|Register/ }).click();
  expect((await submitted).status()).toBe(202);
  await expect(page.getByRole('status').filter({ hasText: /approv|review/i }).last()).toBeVisible();
  await signIn(page, email, password);
  await expect(page.getByText(/awaiting approval/i).first()).toBeVisible();
  expect((await page.request.get('/api/frontend/options/')).status()).toBe(403);

  const adminContext = await browser.newContext({ baseURL });
  try {
    const adminPage = await adminContext.newPage();
    await adminPage.goto(`/admin/auth/user/?provider_enrollment=pending&q=${encodeURIComponent(email)}`);
    await adminPage.locator('#id_username').fill('compose_review_admin');
    await adminPage.locator('#id_password').fill(adminPassword);
    await adminPage.getByRole('button', { name: 'Log in' }).click();
    await adminPage.getByRole('row').filter({ hasText: email }).getByRole('link').first().click();
    await expect(adminPage.getByText('VERT Demo Clinic', { exact: true }).first()).toBeVisible();
    await adminPage.locator('select[name$="-role"]').first().selectOption('veterinarian');
    await adminPage.locator('select[name$="-clinic"]').first().selectOption({ label: 'VERT Demo Clinic' });
    const yesterday = new Date(Date.now() - 86400000).toISOString().slice(0, 10);
    await adminPage.locator('input[name$="-approved_at_0"]').first().fill(yesterday);
    await adminPage.locator('input[name$="-approved_at_1"]').first().fill('09:00:00');
    await adminPage.getByRole('button', { name: 'Save', exact: true }).click();
    await expect(adminPage.locator('.messagelist')).toContainText('was changed successfully');
  } finally {
    await adminContext.close();
  }

  await page.reload();
  await expect(page.getByRole('heading', { name: 'Dashboard', level: 1 })).toBeVisible();
  const session = await (await page.request.get('/api/frontend/session/')).json();
  expect(session.role).toBe('veterinarian');
  expect(session.permissions.pets_create).toBe(true);
  await signOut(page);
});

test('role demos sign in through React and scope protected records', async ({ page }) => {
  test.skip(!demoPassword, 'Run seed_demo on the separate Compose database first.');
  for (const [username, role] of [
    ['demo_owner', 'pet_owner'], ['demo_staff', 'clinic_staff'],
    ['demo_provider', 'veterinarian'], ['demo_admin', 'admin'],
  ]) {
    await signIn(page, username, demoPassword);
    expect((await (await page.request.get('/api/frontend/session/')).json()).role).toBe(role);
    if (role === 'pet_owner') {
      await page.goto('/pets');
      await page.getByRole('link', { name: /View .*Juniper/ }).click();
      await expect(page.getByRole('link', { name: 'Edit pet', exact: true })).toHaveCount(0);
      const session = await (await page.request.get('/api/frontend/session/')).json();
      expect((await page.request.post('/api/frontend/owners/', {
        headers: { 'X-CSRFToken': session.csrf_token }, data: { first_name: 'Forbidden', last_name: 'Write' },
      })).status()).toBe(403);
      if (receiptPath && existsSync(receiptPath)) {
        const fixture = JSON.parse(readFileSync(receiptPath, 'utf8'));
        expect((await page.request.get(`/api/frontend/pets/${fixture.pet}/`)).status()).toBe(404);
      }
    }
    if (role === 'veterinarian' && receiptPath && existsSync(receiptPath)) {
      const fixture = JSON.parse(readFileSync(receiptPath, 'utf8'));
      expect((await page.request.get(`/api/frontend/pets/${fixture.pet}/`)).status()).toBe(404);
      expect((await page.request.get(`/api/frontend/visits/${fixture.visit}/`)).status()).toBe(404);
      const visits = await (await page.request.get('/api/frontend/visits/')).json();
      expect(visits.some((visit) => String(visit.id) === fixture.visit)).toBe(false);
      await page.goto('/visits');
      await expect(page.getByRole('link', { name: 'View Juniper', exact: true }).first()).toBeVisible();
      await page.getByRole('searchbox', { name: 'Search loaded visits' }).fill('Compose browser pet');
      await expect(page.getByRole('heading', { name: 'No matching records' })).toBeVisible();
    }
    if (role === 'admin') {
      await page.goto('/clinics/new');
      await page.getByLabel('Clinic name').fill(`Fictional review clinic ${randomUUID().slice(0, 8)}`);
      const clinic = await save(page, 'clinics');
      await page.getByRole('link', { name: 'Edit clinic', exact: true }).click();
      await page.getByLabel('Address').fill('Fictional clinic address');
      expect(await save(page, 'clinics')).toBe(clinic);
      await expect(page.getByText('Fictional clinic address', { exact: true })).toBeVisible();
    }
    await signOut(page);
  }
});

test('recovery page opens Django and preview stays read-only', async ({ page }) => {
  await page.goto('/forgot-password');
  await page.getByRole('link', { name: 'Open account recovery' }).click();
  await expect(page).toHaveURL(/\/accounts\/password\/reset\/$/);
  if (process.env.VERT_COMPOSE_TEST_CONSOLE_EMAIL) {
    await page.locator('input[name="email"]').fill('demo_owner2@example.test');
    await page.getByRole('button', { name: /reset my password/i }).click();
    await expect(page).toHaveURL(/\/accounts\/password\/reset\/done\/$/);
  }
  await page.goto('/preview/');
  await expect(page.getByRole('heading', { name: 'Dashboard', level: 1 })).toBeVisible();
  await page.goto('/preview/owners/new');
  await expect(page.getByRole('button', { name: 'Save record' })).toBeDisabled();
});

test('existing PostgreSQL records remain readable after a Compose restart', async ({ page }) => {
  test.skip(!process.env.VERT_COMPOSE_RESTART_CHECK || !receiptPath, 'Run after restarting the isolated stack.');
  const fixture = JSON.parse(readFileSync(receiptPath, 'utf8'));
  await signIn(page, 'vert', 'vert');
  await page.goto(`/owners/${fixture.owner}`);
  await expect(page.getByText('Fictional review contact', { exact: true })).toBeVisible();
  await page.goto(`/pets/${fixture.pet}`);
  await expect(page.getByText('Browser review breed', { exact: true })).toBeVisible();
  await page.goto(`/visits/${fixture.visit}`);
  await expect(page.getByText('Fictional findings edited in Compose', { exact: true })).toBeVisible();
  await page.goto(`/medications/${fixture.medication}`);
  await expect(page.getByRole('heading', { name: /^Carprofen$/i, level: 1 })).toBeVisible();
  await expect(page.getByText('Inactive', { exact: true })).toBeVisible();
});
