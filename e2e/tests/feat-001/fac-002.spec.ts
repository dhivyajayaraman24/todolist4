import { expect, test } from '@playwright/test';
import { resetSharedTodoDatabase } from '../../support/sharedTodo';

test(
  'Rejected sign-in explains the failure and allows another attempt',
  { tag: ['@FEAT-001', '@FAC-002'] },
  async ({ page }) => {
    await test.step('Given the isolated identity provider simulation rejects a work account sign-in', async () => {
      resetSharedTodoDatabase();
      await page.route('**/api/auth/login', async (route) => {
        await route.fulfill({
          status: 302,
          headers: { location: '/api/auth/callback?error=access_denied' },
        });
      });
    });

    await test.step('When a team member tries to sign in with that work account', async () => {
      await page.goto('/');
      await page.getByRole('button', { name: 'Sign in with work account' }).click();
    });

    await test.step('Then the sign-in screen explains that sign-in did not succeed', async () => {
      await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
      await expect(page.getByRole('alert')).toContainText(
        'Only active business accounts can access the list. Try signing in again with your work account.',
      );
    });

    await test.step('And the team member can try signing in again with a work account', async () => {
      await expect(page.getByRole('button', { name: 'Sign in with work account' })).toBeEnabled();
    });
  },
);
