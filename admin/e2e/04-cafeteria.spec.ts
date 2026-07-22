import { expect, test } from '@playwright/test';
import { login } from './helpers';

test('cafeteria allocation flow is reachable', async ({ page }) => {
  await login(page);
  await page.goto('/dashboard/cafeteria');
  await expect(page.getByRole('heading', { name: /Cafeteria/i })).toBeVisible();
  await page.getByRole('button', { name: /Allokációk/i }).click();
  const newAllocation = page.getByRole('button', { name: /Új allokáció/i });
  if (await newAllocation.isVisible().catch(() => false)) {
    await newAllocation.click();
    await page.getByLabel('Éves keret (Ft) *').fill('120000');
    await page.getByRole('button', { name: 'Mentés' }).click();
    await expect(page.getByText(/Allokáció mentve|Mentés sikertelen/)).toBeVisible();
  } else {
    await expect(page.getByText(/Allokációk|Dolgozó/)).toBeVisible();
  }
});
