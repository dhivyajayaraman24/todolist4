import { expect, test } from '@playwright/test';
import {
  expectEmptyList,
  resetSharedTodoDatabase,
  signInWithWorkAccount,
} from '../../support/sharedTodo';

test(
  'Empty and whitespace task titles are rejected without changing the list',
  { tag: ['@FEAT-001', '@FAC-004'] },
  async ({ page }) => {
    await test.step('Given an authorized employee is signed in to an empty shared list', async () => {
      resetSharedTodoDatabase();
      await signInWithWorkAccount(page);
      await expectEmptyList(page);
    });

    await test.step('When the employee submits an empty task title', async () => {
      await page.getByRole('button', { name: 'Add task' }).click();
    });

    await test.step('Then the form shows "Enter a task title."', async () => {
      await expect(page.getByText('Enter a task title.', { exact: true })).toBeVisible();
      await expect(page.getByLabel('Task title (required)')).toBeFocused();
    });

    await test.step('And the shared list remains empty', async () => {
      await expectEmptyList(page);
    });

    await test.step('When the employee submits a task title containing only spaces', async () => {
      await page.getByLabel('Task title (required)').fill('   ');
      await page.getByRole('button', { name: 'Add task' }).click();
    });

    await test.step('Then the form shows "Enter a task title."', async () => {
      await expect(page.getByText('Enter a task title.', { exact: true })).toBeVisible();
      await expect(page.getByLabel('Task title (required)')).toBeFocused();
    });

    await test.step('And the shared list remains empty', async () => {
      await expectEmptyList(page);
    });
  },
);
