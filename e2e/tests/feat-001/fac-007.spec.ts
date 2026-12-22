import { expect, test } from '@playwright/test';
import {
  closePageContext,
  expectTaskVisibleInSection,
  readSharedTodoSeed,
  resetSharedTodoDatabase,
  signInInNewSession,
  signInWithWorkAccount,
  taskRowInSection,
} from '../../support/sharedTodo';

test(
  "Employee completes another account's task and another account sees it later",
  { tag: ['@FEAT-001', '@FAC-007'] },
  async ({ browser, page }) => {
    const title = 'Call the afternoon courier';
    const seededTasks = readSharedTodoSeed('FAC-007');
    let employeePage;
    let viewerPage;

    await test.step('Given an authorized owner has already added "Call the afternoon courier" as an open task', async () => {
      resetSharedTodoDatabase(seededTasks);
      await signInWithWorkAccount(page);
      await expectTaskVisibleInSection(page, 'Open tasks', title);
    });

    await test.step('And an authorized employee is signed in to the same shared list', async () => {
      employeePage = await signInInNewSession(browser);
      await expectTaskVisibleInSection(employeePage, 'Open tasks', title);
    });

    await test.step('When the employee marks "Call the afternoon courier" complete', async () => {
      await employeePage.getByRole('button', { name: `Mark complete: ${title}` }).click();
    });

    await test.step('Then the task moves to the Completed tasks section', async () => {
      await expectTaskVisibleInSection(employeePage, 'Completed tasks', title);
      await expect(taskRowInSection(employeePage, 'Open tasks', title)).toHaveCount(0);
    });

    await test.step('When another authorized account loads the shared list later', async () => {
      viewerPage = await signInInNewSession(browser);
    });

    await test.step('Then "Call the afternoon courier" appears completed in the shared list', async () => {
      await expectTaskVisibleInSection(viewerPage, 'Completed tasks', title);
      await expect(taskRowInSection(viewerPage, 'Completed tasks', title).getByText('Completed', { exact: true })).toBeVisible();
      await closePageContext(employeePage);
      await closePageContext(viewerPage);
    });
  },
);
