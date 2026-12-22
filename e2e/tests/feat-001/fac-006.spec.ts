import { expect, test } from '@playwright/test';
import {
  addTask,
  expectEmptyList,
  expectTaskVisibleInSection,
  resetSharedTodoDatabase,
  signInWithWorkAccount,
  taskSection,
} from '../../support/sharedTodo';

test(
  'Empty list directs the team to add the first task',
  { tag: ['@FEAT-001', '@FAC-006'] },
  async ({ page }) => {
    const title = 'Print the weekly appointment sheet';

    await test.step('Given an authorized employee is signed in to an empty shared list', async () => {
      resetSharedTodoDatabase();
      await signInWithWorkAccount(page);
    });

    await test.step('When the employee views the shared list', async () => {
      await expect(page.getByRole('heading', { name: 'Shared To-Do List' })).toBeVisible();
    });

    await test.step('Then "No tasks yet" directs the employee to the task form', async () => {
      await expectEmptyList(page);
      await expect(page.getByRole('heading', { name: 'Add a task' })).toBeVisible();
      await expect(page.getByLabel('Task title (required)')).toBeVisible();
    });

    await test.step('When the employee adds "Print the weekly appointment sheet"', async () => {
      await addTask(page, title);
    });

    await test.step('Then the shared list shows "Print the weekly appointment sheet" as the first open task', async () => {
      await expectTaskVisibleInSection(page, 'Open tasks', title);
      await expect(taskSection(page, 'Open tasks').locator('li').first()).toContainText(title);
    });
  },
);
