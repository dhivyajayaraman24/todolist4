import { test } from '@playwright/test';
import {
  addTask,
  closePageContext,
  expectEmptyList,
  expectTaskVisibleInSection,
  resetSharedTodoDatabase,
  signInInNewSession,
  signInWithWorkAccount,
} from '../../support/sharedTodo';

test(
  'A new open task appears for another authorized team member',
  { tag: ['@FEAT-001', '@FAC-003'] },
  async ({ browser, page }) => {
    const title = 'Prepare the closing register count';
    let employeePage;

    await test.step('Given an authorized owner is signed in to an empty shared list', async () => {
      resetSharedTodoDatabase();
      await signInWithWorkAccount(page);
      await expectEmptyList(page);
    });

    await test.step('When the owner adds "Prepare the closing register count"', async () => {
      await addTask(page, title);
    });

    await test.step('Then the task appears as open in the shared list', async () => {
      await expectTaskVisibleInSection(page, 'Open tasks', title);
    });

    await test.step('When an authorized employee loads the shared list later', async () => {
      employeePage = await signInInNewSession(browser);
    });

    await test.step('Then the employee sees "Prepare the closing register count" as an open task', async () => {
      await expectTaskVisibleInSection(employeePage, 'Open tasks', title);
      await closePageContext(employeePage);
    });
  },
);
