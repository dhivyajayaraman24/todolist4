import { expect, test } from '@playwright/test';

test(
  'Shared To-Do List shell opens and the backend reports healthy',
  { tag: ['@FEAT-000', '@FAC-001'] },
  async ({ page }) => {
    let healthResponse: Awaited<ReturnType<typeof page.request.get>>;

    await test.step('Given the Shared To-Do List preview is running', async () => {
      const response = await page.request.get('/api/health');
      expect(response.ok()).toBe(true);
    });

    await test.step('When a reviewer opens the preview', async () => {
      await page.goto('/');
    });

    await test.step('Then the Shared To-Do List shell is visible', async () => {
      await expect(page.getByRole('heading', { name: 'Shared To-Do List' })).toBeVisible();
    });

    await test.step('When the reviewer requests the backend health endpoint', async () => {
      healthResponse = await page.request.get('/api/health');
    });

    await test.step('Then the backend responds that the service is healthy', async () => {
      expect(healthResponse.ok()).toBe(true);
      await expect(healthResponse).toBeOK();
      await expect(healthResponse.json()).resolves.toEqual({ status: 'ok' });
    });
  },
);
