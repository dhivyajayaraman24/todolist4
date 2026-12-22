import { expect, test } from '@playwright/test';
import {
  bootstrapPreviewData,
  previewCredentials,
  queryPreviewDatabase,
  readScenarioSeed,
} from '../../support/foundation';

const normalizeApostrophes = (value: string) => value.replace(/[\u2018\u2019]/g, "'");

test(
  'Isolated preview bootstrap is repeatable',
  { tag: ['@FEAT-000', '@FAC-002'] },
  async ({ page }) => {
    const expectedTasks = readScenarioSeed('FAC-002');
    let firstBootstrap: { accountEmail: string | null; tasksSeeded: number };
    let secondBootstrap: { accountEmail: string | null; tasksSeeded: number };

    await test.step('Given an empty isolated preview database has been initialized', async () => {
      const accounts = queryPreviewDatabase<{ count: number }>('SELECT COUNT(*) AS count FROM preview_account');
      const tasks = queryPreviewDatabase<{ count: number }>('SELECT COUNT(*) AS count FROM task');
      expect(accounts).toEqual([{ count: 0 }]);
      expect(tasks).toEqual([{ count: 0 }]);
    });

    await test.step('When bootstrap provisions access and starter tasks for the preview', async () => {
      firstBootstrap = bootstrapPreviewData();
      expect(firstBootstrap).toEqual({
        accountEmail: previewCredentials.email,
        tasksSeeded: expectedTasks.length,
      });
    });

    await test.step('Then the runtime-provisioned account can sign in through the backend', async () => {
      const response = await page.request.post('/api/auth/preview-login', {
        data: previewCredentials,
      });
      await expect(response).toBeOK();
      await expect(response.json()).resolves.toEqual({ ok: true, role: 'reviewer' });
    });

    await test.step('And the starter tasks are available for the signed-in account', async () => {
      const response = await page.request.get('/api/tasks');
      await expect(response).toBeOK();
      const tasks = (await response.json()).map((task: { title: string }) => ({
        ...task,
        title: normalizeApostrophes(task.title),
      }));
      expect(tasks).toHaveLength(expectedTasks.length);
      expect(tasks).toEqual(
        expect.arrayContaining(
          expectedTasks.map((task) =>
            expect.objectContaining({
              id: task.id,
              title: task.title,
              status: task.status,
            }),
          ),
        ),
      );
    });

    await test.step('When bootstrap is run again for the same preview database', async () => {
      secondBootstrap = bootstrapPreviewData();
      expect(secondBootstrap).toEqual({
        accountEmail: previewCredentials.email,
        tasksSeeded: 0,
      });
    });

    await test.step('Then only one configured preview account exists', async () => {
      const accounts = queryPreviewDatabase<{ count: number }>(
        'SELECT COUNT(*) AS count FROM preview_account WHERE email = ?',
        [previewCredentials.email],
      );
      expect(accounts).toEqual([{ count: 1 }]);
    });

    await test.step('And the same starter tasks remain without duplicates', async () => {
      const response = await page.request.get('/api/tasks');
      await expect(response).toBeOK();
      const tasks = (await response.json()).map((task: { title: string }) => ({
        ...task,
        title: normalizeApostrophes(task.title),
      }));
      expect(tasks).toHaveLength(expectedTasks.length);
      expect(tasks).toEqual(
        expect.arrayContaining(
          expectedTasks.map((task) =>
            expect.objectContaining({
              id: task.id,
              title: task.title,
              status: task.status,
            }),
          ),
        ),
      );

      const taskCounts = queryPreviewDatabase<{ id: string; count: number }>(
        `SELECT id, COUNT(*) AS count FROM task WHERE id IN (${expectedTasks
          .map(() => '?')
          .join(', ')}) GROUP BY id ORDER BY id`,
        expectedTasks.map((task) => task.id),
      );
      expect(taskCounts).toEqual(
        expectedTasks
          .map((task) => ({ id: task.id, count: 1 }))
          .sort((left, right) => left.id.localeCompare(right.id)),
      );
    });
  },
);
