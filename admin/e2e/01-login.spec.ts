import { expect, test } from '@playwright/test';
import { login } from './helpers';

test('admin login redirects to dashboard', async ({ page }) => {
  await login(page);
  await expect(page.getByRole('heading', { name: /dashboard|áttekintés/i })).toBeVisible();
});
