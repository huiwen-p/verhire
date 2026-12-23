import { expect, test } from '@playwright/test';

test('renders VeriHire workspace shell', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'VeriHire Workspace' })).toBeVisible();
});
