import {
  ApiError,
  completeTask,
  createTask,
  fetchSession,
  fetchTasks,
  logoutSession,
  previewLogin,
  startProviderSignIn,
} from './session.js';

function jsonResponse(payload, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(payload),
  };
}

beforeEach(() => {
  global.fetch = jest.fn();
});

afterEach(() => {
  jest.restoreAllMocks();
  delete global.fetch;
});

/**
 * feature_id: bf9f3aea6fba41339361f909678b942e
 * run_id: bf9f3aea6fba41339361f909678b942e
 * task_id: TASK-003
 * acceptance_criterion: AC-004
 * Verifies session bootstrap uses the relative backend contract.
 */
test('fetches the current session with same-origin credentials', async () => {
  const session = {
    authenticated: false,
    csrf_token: null,
    mode: 'hosted',
    isolated_preview: false,
  };
  global.fetch.mockResolvedValueOnce(jsonResponse(session));

  await expect(fetchSession()).resolves.toEqual(session);

  expect(global.fetch).toHaveBeenCalledWith('/api/auth/session', {
    credentials: 'same-origin',
    headers: {
      Accept: 'application/json',
    },
  });
});

/**
 * feature_id: bf9f3aea6fba41339361f909678b942e
 * run_id: bf9f3aea6fba41339361f909678b942e
 * task_id: TASK-003
 * acceptance_criterion: AC-005
 * Verifies isolated preview credentials post only to the backend endpoint.
 */
test('posts preview credentials without disclosing them in frontend state', async () => {
  global.fetch.mockResolvedValueOnce(jsonResponse({ ok: true }));

  await expect(
    previewLogin({
      email: 'owner@example.com',
      password: 'entered-by-user',
    }),
  ).resolves.toEqual({ ok: true });

  expect(global.fetch).toHaveBeenCalledWith('/api/auth/preview-login', {
    body: JSON.stringify({
      email: 'owner@example.com',
      password: 'entered-by-user',
    }),
    credentials: 'same-origin',
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
    },
    method: 'POST',
  });
});

/**
 * feature_id: bf9f3aea6fba41339361f909678b942e
 * run_id: bf9f3aea6fba41339361f909678b942e
 * task_id: TASK-003
 * acceptance_criterion: AC-004
 * Verifies task writes include the active CSRF token on relative API calls.
 */
test('writes task changes with csrf protection', async () => {
  const createdTask = {
    id: 'task-1',
    title: 'Confirm vendor pickup',
    status: 'open',
  };
  const completedTask = {
    ...createdTask,
    status: 'completed',
  };
  global.fetch
    .mockResolvedValueOnce(jsonResponse([createdTask]))
    .mockResolvedValueOnce(jsonResponse(createdTask, 201))
    .mockResolvedValueOnce(jsonResponse(completedTask))
    .mockResolvedValueOnce({ ok: true, status: 204 });

  await expect(fetchTasks()).resolves.toEqual([createdTask]);
  await expect(createTask('Confirm vendor pickup', 'csrf-1')).resolves.toEqual(
    createdTask,
  );
  await expect(completeTask('task-1', 'csrf-1')).resolves.toEqual(
    completedTask,
  );
  await expect(logoutSession('csrf-1')).resolves.toBeNull();

  expect(global.fetch.mock.calls[1]).toEqual([
    '/api/tasks',
    {
      body: JSON.stringify({ title: 'Confirm vendor pickup' }),
      credentials: 'same-origin',
      headers: {
        Accept: 'application/json',
        'Content-Type': 'application/json',
        'X-CSRF-Token': 'csrf-1',
      },
      method: 'POST',
    },
  ]);
  expect(global.fetch.mock.calls[2][0]).toBe('/api/tasks/task-1/completion');
  expect(global.fetch.mock.calls[3][0]).toBe('/api/auth/logout');
});

/**
 * feature_id: bf9f3aea6fba41339361f909678b942e
 * run_id: bf9f3aea6fba41339361f909678b942e
 * task_id: TASK-003
 * acceptance_criterion: AC-004
 * Verifies failed backend responses are normalized before reaching the UI.
 */
test('normalizes failed backend responses', async () => {
  global.fetch.mockResolvedValueOnce(jsonResponse({}, 503));

  await expect(fetchSession()).rejects.toMatchObject({
    name: 'ApiError',
    status: 503,
    code: 'service_unavailable',
  });
});

/**
 * feature_id: bf9f3aea6fba41339361f909678b942e
 * run_id: bf9f3aea6fba41339361f909678b942e
 * task_id: TASK-003
 * acceptance_criterion: AC-004
 * Verifies provider sign-in leaves through the relative backend login route.
 */
test('starts provider sign-in through a relative assignment target', () => {
  const target = { assign: jest.fn() };

  startProviderSignIn(target);

  expect(target.assign).toHaveBeenCalledWith('/api/auth/login');
  expect(new ApiError('Request failed.')).toBeInstanceOf(Error);
});
