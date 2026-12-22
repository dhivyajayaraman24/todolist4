import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

export type SeedTask = {
  id: string;
  title: string;
  status: string;
};

type FoundationSeed = {
  tasks: SeedTask[];
  scenarios: Record<string, string[]>;
};

export const e2eRoot = process.cwd();
export const previewDatabasePath = path.join(e2eRoot, '.tmp', 'preview.sqlite3');

export const previewCredentials = {
  email: 'reviewer@example.com',
  password: 'preview-password',
};

export function readScenarioSeed(facId: string): SeedTask[] {
  const seedPath = path.join(e2eRoot, 'fixtures', 'feat-000-foundation.seed.json');
  const seed = JSON.parse(fs.readFileSync(seedPath, 'utf8')) as FoundationSeed;
  const taskById = new Map(seed.tasks.map((task) => [task.id, task]));
  return (seed.scenarios[facId] ?? []).map((id) => {
    const task = taskById.get(id);
    if (!task) {
      throw new Error(`Seed task ${id} was not found for ${facId}.`);
    }
    return task;
  });
}

export function bootstrapPreviewData(): { accountEmail: string | null; tasksSeeded: number } {
  const output = execFileSync(
    'bash',
    [
      '-lc',
      [
        'if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi',
        '.venv/bin/python -m pip install -r requirements.txt >/dev/null',
        '.venv/bin/python -m api.seed_demo_access',
      ].join(' && '),
    ],
    {
      cwd: path.join(e2eRoot, '..', 'backend'),
      env: {
        ...process.env,
        PREVIEW_MODE: 'true',
        APP_ENV: 'preview',
        SEED_INITIAL_LOGIN: 'true',
        SEED_ADMIN_EMAIL: previewCredentials.email,
        SEED_ADMIN_PASSWORD: previewCredentials.password,
        SEED_ADMIN_ROLE: 'reviewer',
        DATABASE_URL: `sqlite:///${previewDatabasePath}`,
      },
      encoding: 'utf8',
    },
  );
  return JSON.parse(output);
}

export function queryPreviewDatabase<T>(sql: string, params: unknown[] = []): T[] {
  const script = [
    'import json, sqlite3, sys',
    'connection = sqlite3.connect(sys.argv[1])',
    'connection.row_factory = sqlite3.Row',
    'rows = connection.execute(sys.argv[2], json.loads(sys.argv[3])).fetchall()',
    'print(json.dumps([dict(row) for row in rows]))',
  ].join('\n');
  const output = execFileSync(
    'python3',
    ['-c', script, previewDatabasePath, sql, JSON.stringify(params)],
    { encoding: 'utf8' },
  );
  return JSON.parse(output) as T[];
}
