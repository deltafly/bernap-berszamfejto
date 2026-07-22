import { expect, test } from '@playwright/test';
import { login } from './helpers';

test('time-off page exposes approval workflow', async ({ page }) => {
  await login(page);
  await page.goto('/dashboard/time-off');
  await expect(page.getByRole('heading', { name: /Szabadság|Távollét/i })).toBeVisible();
  await expect(page.getByText(/Jóváhagy|Elutasít|Nincs|kérelem/i)).toBeVisible();
});
