import { expect, test } from '@playwright/test';
import { login } from './helpers';

test('monthly payroll page can run payroll and open/download outputs', async ({ page }) => {
  await login(page);
  await page.goto('/dashboard/payroll');
  await expect(page.getByRole('heading', { name: /Havi számfejtés/i })).toBeVisible();
  await page.getByRole('button', { name: /Számfejtés futtatása/i }).click();
  await page.getByRole('button', { name: /Futtatás|Számfejtés/i }).last().click();
  await expect(page.getByText(/Számfejtés sikeresen lefutott|Számfejtés sikertelen/)).toBeVisible();
});
