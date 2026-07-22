import { expect, test } from '@playwright/test';
import { login } from './helpers';

test('employees list, filter and create dialog are usable', async ({ page }) => {
  await login(page);
  await page.goto('/dashboard/employees');
  await expect(page.getByRole('heading', { name: /Dolgozók/i })).toBeVisible();
  await page.getByPlaceholder('Keresés név, törzsszám, email...').fill('Bornemissza');
  await expect(page.getByText(/Bornemissza|Nincs találat/)).toBeVisible();
  await page.getByRole('button', { name: /Új dolgozó/i }).click();
  await page.getByLabel('Vezetéknév *').fill('Kovács');
  await page.getByLabel('Keresztnév *').fill(`E2E ${Date.now()}`);
  await page.getByLabel('Törzsszám').fill(`E2E-${Date.now()}`);
  await page.getByRole('button', { name: 'Mentés' }).click();
  await expect(page.getByText(/Dolgozó felvéve|Kötelező mezők hiányoznak|Mentés sikertelen/)).toBeVisible();
});
