import { expect, test } from '@playwright/test';
import {
  readSharedTodoSeed,
  resetSharedTodoDatabase,
  signInWithWorkAccount,
  taskRowInSection,
  taskSection,
} from '../../support/sharedTodo';

test(
  'Open and completed sections show counts with completed work distinct',
  { tag: ['@FEAT-001', '@FAC-005'] },
  async ({ page }) => {
    const seededTasks = readSharedTodoSeed('FAC-005');
    const openTasks = seededTasks.filter((task) => task.status === 'open');
    const completedTasks = seededTasks.filter((task) => task.status === 'completed');

    await test.step('Given an authorized owner is signed in to a shared list with open and completed routine work', async () => {
      resetSharedTodoDatabase(seededTasks);
      await signInWithWorkAccount(page);
    });

    await test.step('When the owner views the shared list', async () => {
      await expect(page.getByRole('heading', { name: 'Shared To-Do List' })).toBeVisible();
    });

    await test.step('Then the Open tasks section shows the number of open tasks', async () => {
      await expect(taskSection(page, 'Open tasks').locator('.count-badge')).toHaveText(String(openTasks.length));
    });

    await test.step('And the Completed tasks section shows the number of completed tasks', async () => {
      await expect(taskSection(page, 'Completed tasks').locator('.count-badge')).toHaveText(String(completedTasks.length));
    });

    await test.step('And every completed task is visually distinct from open tasks', async () => {
      for (const task of completedTasks) {
        const row = taskRowInSection(page, 'Completed tasks', task.title);
        await expect(row).toHaveClass(/task-row-completed/);
        await expect(row.getByText('Completed', { exact: true })).toBeVisible();
      }
      for (const task of openTasks) {
        await expect(taskRowInSection(page, 'Open tasks', task.title).getByText('Completed', { exact: true })).toHaveCount(0);
      }
    });

    await test.step('And every completed task appears below all open tasks', async () => {
      const lastOpenBox = await taskRowInSection(page, 'Open tasks', openTasks.at(-1)?.title ?? '').boundingBox();
      const firstCompletedBox = await taskRowInSection(page, 'Completed tasks', completedTasks[0].title).boundingBox();
      expect(lastOpenBox).not.toBeNull();
      expect(firstCompletedBox).not.toBeNull();
      expect(firstCompletedBox!.y).toBeGreaterThan(lastOpenBox!.y);
    });
  },
);
