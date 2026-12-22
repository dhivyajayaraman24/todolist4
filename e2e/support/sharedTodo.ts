import { expect, type Browser, type Locator, type Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

export type SeedTask = {
  id: string;
  title: string;
  status: 'open' | 'completed';
};

type SharedTodoSeed = {
  tasks: SeedTask[];
  scenarios: Record<string, string[]>;
};

export const e2eRoot = process.cwd();
export const databasePath = path.join(e2eRoot, '.tmp', 'preview.sqlite3');

export function readSharedTodoSeed(facId: string): SeedTask[] {
  const seedPath = path.join(e2eRoot, 'fixtures', 'feat-001-shared-to-do-list.seed.json');
  const seed = JSON.parse(fs.readFileSync(seedPath, 'utf8')) as SharedTodoSeed;
  const taskById = new Map(seed.tasks.map((task) => [task.id, task]));
  return (seed.scenarios[facId] ?? []).map((id) => {
    const task = taskById.get(id);
    if (!task) {
      throw new Error(`Seed task ${id} was not found for ${facId}.`);
    }
    return task;
  });
}

export function resetSharedTodoDatabase(tasks: SeedTask[] = []): void {
  const script = [
    'import json, sqlite3, sys',
    'database_path = sys.argv[1]',
    'tasks = json.loads(sys.argv[2])',
    'connection = sqlite3.connect(database_path)',
    'try:',
    '    connection.execute("PRAGMA foreign_keys = ON")',
    '    for table in ("audit_event", "server_session", "auth_flow_state", "provider_identity", "preview_account", "seed_bookkeeping", "task"):',
    '        connection.execute(f"DELETE FROM {table}")',
    '    for index, task in enumerate(tasks):',
    '        created_at = f"2026-12-22 09:{index:02d}:00+00:00"',
    '        completed_at = f"2026-12-22 10:{index:02d}:00+00:00" if task["status"] == "completed" else None',
    '        connection.execute(',
    '            "INSERT INTO task (id, title, status, created_at, completed_at) VALUES (?, ?, ?, ?, ?)",',
    '            (task["id"], task["title"], task["status"], created_at, completed_at),',
    '        )',
    '    connection.commit()',
    'finally:',
    '    connection.close()',
  ].join('\n');
  execFileSync('python3', ['-c', script, databasePath, JSON.stringify(tasks)], {
    encoding: 'utf8',
  });
}

export async function signInWithWorkAccount(page: Page): Promise<void> {
  await page.goto('/');
  const sessionBootstrap = page.waitForResponse((response) => (
    response.url().includes('/api/auth/session')
      && response.request().resourceType() === 'fetch'
  ));
  await page.getByRole('button', { name: 'Sign in with work account' }).click();
  const sessionResponse = await sessionBootstrap;
  expect(
    sessionResponse.ok(),
    `Expected provider sign-in to bootstrap an authenticated session, got ${sessionResponse.status()}.`,
  ).toBe(true);
  await expect(page.getByRole('heading', { name: 'Shared To-Do List' })).toBeVisible();
}

export async function signInInNewSession(browser: Browser): Promise<Page> {
  const context = await browser.newContext();
  const page = await context.newPage();
  await signInWithWorkAccount(page);
  return page;
}

export function taskSection(page: Page, name: 'Open tasks' | 'Completed tasks'): Locator {
  return page.locator('section.task-section').filter({
    has: page.getByRole('heading', { name }),
  });
}

export function taskRowInSection(
  page: Page,
  sectionName: 'Open tasks' | 'Completed tasks',
  title: string,
): Locator {
  return taskSection(page, sectionName).locator('li').filter({
    has: page.getByText(title, { exact: true }),
  });
}

export async function expectTaskVisibleInSection(
  page: Page,
  sectionName: 'Open tasks' | 'Completed tasks',
  title: string,
): Promise<void> {
  await expect(taskRowInSection(page, sectionName, title)).toBeVisible();
}

export async function addTask(page: Page, title: string): Promise<void> {
  await page.getByLabel('Task title (required)').fill(title);
  await page.getByRole('button', { name: 'Add task' }).click();
  await expectTaskVisibleInSection(page, 'Open tasks', title);
}

export async function expectEmptyList(page: Page): Promise<void> {
  await expect(page.getByRole('heading', { name: 'No tasks yet' })).toBeVisible();
  await expect(page.getByText('Add the first task using the form above.')).toBeVisible();
  await expect(taskSection(page, 'Open tasks')).toHaveCount(0);
  await expect(taskSection(page, 'Completed tasks')).toHaveCount(0);
}

export async function expectSeededTasks(page: Page, tasks: SeedTask[]): Promise<void> {
  for (const task of tasks.filter((item) => item.status === 'open')) {
    await expectTaskVisibleInSection(page, 'Open tasks', task.title);
  }
  for (const task of tasks.filter((item) => item.status === 'completed')) {
    await expectTaskVisibleInSection(page, 'Completed tasks', task.title);
  }
}

export async function closePageContext(page: Page): Promise<void> {
  await page.context().close();
}
