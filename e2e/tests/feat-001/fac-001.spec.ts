import { expect, test } from '@playwright/test';
import {
  closePageContext,
  expectSeededTasks,
  readSharedTodoSeed,
  resetSharedTodoDatabase,
  signInInNewSession,
  signInWithWorkAccount,
} from '../../support/sharedTodo';

test(
  'Owner and employee sign in and see the same shared tasks',
  { tag: ['@FEAT-001', '@FAC-001'] },
  async ({ browser, page }) => {
    const seededTasks = readSharedTodoSeed('FAC-001');
    let employeePage;

    await test.step('Given the isolated identity provider simulation accepts an owner account', async () => {
      resetSharedTodoDatabase(seededTasks);
    });

    await test.step('And the shared list contains open and completed routine work', async () => {
      const response = await page.request.get('/api/tasks');
      expect(response.status()).toBe(401);
    });

    await test.step('When the owner signs in with a work account', async () => {
      await signInWithWorkAccount(page);
    });

    await test.step('Then the owner sees the shared list with the same open and completed tasks', async () => {
      await expectSeededTasks(page, seededTasks);
    });

    await test.step('When an employee signs in with a work account from another browser session', async () => {
      employeePage = await signInInNewSession(browser);
    });

    await test.step('Then the employee sees the same shared list as the owner', async () => {
      await expectSeededTasks(employeePage, seededTasks);
      await closePageContext(employeePage);
    });
  },
);
