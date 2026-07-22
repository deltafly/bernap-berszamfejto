import { expect, type Page } from '@playwright/test';

export async function login(page: Page) {
  await page.goto('/login');
  await page.getByLabel('Email').fill('admin@demo.hu');
  await page.getByLabel('Jelszó').fill('test1234');
  await page.getByRole('button', { name: 'Belépés' }).click();
  await expect(page).toHaveURL(/\/dashboard/);
}
