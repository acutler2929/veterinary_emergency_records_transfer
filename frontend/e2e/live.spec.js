import { execFileSync } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { expect, test } from '@playwright/test';

const password = process.env.VERT_E2E_PASSWORD;
const python = process.env.VERT_E2E_PYTHON || 'python';
const repository = fileURLToPath(new URL('../../', import.meta.url));

test.use({ trace: 'off' });

async function signIn(page, username) {
  await page.goto('/login');
  await page.getByLabel('Username').fill(username);
  await page.getByLabel(/^Password/).fill(password);
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Dashboard', level: 1 })).toBeVisible();
}

function authorizeOwner(id, username) {
  // Use the same link and approval fields the Django admin sets for an account.
  execFileSync(python, ['manage.py', 'shell', '-c', [
    'import os',
    'from django.conf import settings',
    'from django.contrib.auth import get_user_model',
    'from django.db import transaction',
    'from django.utils import timezone',
    'from apps.vert_core.models import Owner, Profile',
    'assert settings.DEBUG and settings.DATABASES["default"]["HOST"] in {"127.0.0.1", "localhost", "::1"}',
    'with transaction.atomic():',
    '    owner = Owner.objects.get(pk=os.environ["VERT_E2E_OWNER_ID"], user__isnull=True)',
    '    user = get_user_model().objects.create_user(os.environ["VERT_E2E_OWNER_USERNAME"], password=os.environ["VERT_E2E_PASSWORD"])',
    '    Owner.objects.filter(pk=owner.pk).update(user=user)',
    '    Profile.objects.filter(user=user).update(role=Profile.Role.PET_OWNER, approved_at=timezone.now())',
  ].join('\n')], {
    cwd: repository,
    env: { ...process.env, VERT_E2E_OWNER_ID: id, VERT_E2E_OWNER_USERNAME: username },
    stdio: 'pipe',
  });
}

async function save(page, resource) {
  await page.getByRole('button', { name: 'Save record', exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`/${resource}/[0-9]+/?$`));
  return new URL(page.url()).pathname.split('/').filter(Boolean).at(-1);
}

test('PostgreSQL provider workflow persists records and grants the linked owner read-only access', async ({ page, browser }) => {
  test.skip(!password, 'Run against the isolated PostgreSQL fixture server with VERT_E2E_PASSWORD set.');
  test.setTimeout(60_000);
  const suffix = randomUUID().slice(0, 8);
  const lastName = `Workflow-${suffix}`;
  const petName = `Test pet ${suffix}`;
  const username = `test_owner_${suffix}`;

  await signIn(page, 'demo_provider');
  await page.goto('/owners/new');
  await page.getByLabel('First name').fill('Playwright');
  await page.getByLabel('Last name').fill(lastName);
  await page.getByLabel('Emergency contact name').fill('Fictional contact');
  const ownerId = await save(page, 'owners');
  await page.reload();
  await expect(page.getByText('Fictional contact', { exact: true })).toBeVisible();

  await page.goto('/pets/new');
  await page.getByLabel(/^Owner\b/).selectOption(ownerId);
  await page.getByLabel('Pet name').fill(petName);
  await page.getByLabel('Species').selectOption('dog');
  const petId = await save(page, 'pets');

  const options = await (await page.request.get('/api/frontend/options/')).json();
  await page.goto(`/visits/new?pet_id=${petId}`);
  await page.getByLabel(/^Pet\b/).selectOption(petId);
  await page.getByLabel(/^Clinic\b/).selectOption(String(options.clinics[0].id));
  await page.getByLabel(/^Clinician\b/).selectOption(String(options.clinicians[0].id));
  await page.getByLabel('Entry type').selectOption('checkup');
  await page.getByLabel('Visit date and time').fill('2026-01-05T10:30');
  await page.getByLabel('Visit status').selectOption('completed');
  await page.getByLabel('Presenting concern').fill('Integration checkup');
  await page.getByLabel('Examination findings').fill('Fictional exam findings');
  const visitId = await save(page, 'visits');
  await page.reload();
  await expect(page.getByText('Fictional exam findings', { exact: true })).toBeVisible();

  await page.goto(`/medications/new?pet_id=${petId}`);
  await page.getByLabel(/^Pet\b/).selectOption(petId);
  await page.getByLabel('Associated visit').selectOption(visitId);
  await page.getByRole('combobox', { name: 'Medication name' }).fill('Fixture');
  await page.getByRole('option', { name: 'Fixture medication' }).click();
  await page.getByLabel('Dosage / directions').fill('Fictional directions recorded by the test provider');
  await page.getByLabel('Medication status').selectOption('active');
  const medicationId = await save(page, 'medications');
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Fixture medication', level: 1 })).toBeVisible();
  await page.getByRole('link', { name: 'Edit medication', exact: true }).click();
  await page.getByLabel('Medication status').selectOption('inactive');
  expect(await save(page, 'medications')).toBe(medicationId);
  await page.reload();
  const medication = await (await page.request.get(`/api/frontend/medications/${medicationId}/`)).json();
  expect(medication).toMatchObject({
    pet_id: Number(petId), visit_id: Number(visitId), catalog_source: 'openfda',
    active_ingredient: 'Fixture ingredient', clinical_attention: 'NOT_REVIEWED', status: 'inactive',
  });

  const owners = await (await page.request.get('/api/frontend/owners/')).json();
  const otherOwner = owners.find((owner) => String(owner.id) !== ownerId);
  expect(otherOwner).toBeDefined();
  authorizeOwner(ownerId, username);
  const ownerBrowser = await browser.newContext({ baseURL: new URL(page.url()).origin });
  try {
    const ownerPage = await ownerBrowser.newPage();
    await signIn(ownerPage, username);
    await ownerPage.goto(`/pets/${petId}`);
    await expect(ownerPage.getByRole('heading', { name: petName, level: 1 })).toBeVisible();
    await expect(ownerPage.getByRole('link', {
      name: 'Fixture medication Fictional directions recorded by the test provider Inactive', exact: true,
    })).toHaveAttribute('href', `/medications/${medicationId}`);
    await expect(ownerPage.getByRole('link', { name: 'Edit pet', exact: true })).toHaveCount(0);
    await ownerPage.goto(`/visits/${visitId}`);
    await expect(ownerPage.getByText('Fictional exam findings', { exact: true })).toBeVisible();
    await expect(ownerPage.getByRole('link', { name: 'Edit documentation' })).toHaveCount(0);
    const session = await (await ownerPage.request.get('/api/frontend/session/')).json();
    expect((await ownerPage.request.patch(`/api/frontend/medications/${medicationId}/`, {
      headers: { 'X-CSRFToken': session.csrf_token }, data: { status: 'active' },
    })).status()).toBe(403);
    expect((await ownerPage.request.get(`/api/frontend/owners/${otherOwner.id}/`)).status()).toBe(404);
  } finally {
    await ownerBrowser.close();
  }
});
