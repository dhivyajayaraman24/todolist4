import { defineConfig, devices } from '@playwright/test';

const backendCommand = [
  'mkdir -p .tmp',
  'rm -f .tmp/preview.sqlite3',
  'cd ../backend',
  'if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi',
  '.venv/bin/python -m pip install -r requirements.txt',
  'PREVIEW_MODE=true APP_ENV=preview SHOW_LOGIN_CREDENTIALS=true SEED_INITIAL_LOGIN=true SEED_ADMIN_EMAIL=reviewer@example.com SEED_ADMIN_PASSWORD=preview-password SEED_ADMIN_ROLE=reviewer DATABASE_URL=sqlite:///$(pwd)/../e2e/.tmp/preview.sqlite3 .venv/bin/python -m uvicorn api.main:app --host 127.0.0.1 --port 8000',
].join(' && ');

const frontendCommand = [
  'cd ../frontend',
  'if [ -f package-lock.json ]; then npm ci; else npm install; fi',
  'npm run dev -- --host 127.0.0.1 --port 5173',
].join(' && ');

export default defineConfig({
  testDir: './tests',
  workers: 1,
  fullyParallel: false,
  retries: 0,
  use: {
    baseURL: 'http://127.0.0.1:5173',
    headless: true,
    trace: 'on',
    screenshot: 'on',
    video: 'on',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
  webServer: [
    {
      command: `bash -lc ${JSON.stringify(backendCommand)}`,
      cwd: '.',
      url: 'http://127.0.0.1:8000/api/health',
      reuseExistingServer: false,
      timeout: 180000,
    },
    {
      command: `bash -lc ${JSON.stringify(frontendCommand)}`,
      cwd: '.',
      url: 'http://127.0.0.1:5173',
      reuseExistingServer: false,
      timeout: 180000,
    },
  ],
});
