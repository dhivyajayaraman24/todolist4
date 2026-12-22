import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { renderToStaticMarkup } from 'react-dom/server';

import { startProviderSignIn } from './api/session.js';
import App from './App.jsx';
import SignIn from './components/SignIn.jsx';

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

const AUTHENTICATED_SESSION = {
  authenticated: true,
  csrf_token: 'csrf-token',
  mode: 'hosted',
  isolated_preview: false,
};
const SIGNED_OUT_SESSION = {
  authenticated: false,
  csrf_token: null,
  mode: 'hosted',
  isolated_preview: false,
};
const PREVIEW_SESSION = {
  ...SIGNED_OUT_SESSION,
  mode: 'preview',
  isolated_preview: true,
};

function jsonResponse(payload, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(payload),
  };
}

function emptyResponse() {
  return {
    ok: true,
    status: 204,
  };
}

function setInputValue(input, value) {
  const setter = Object.getOwnPropertyDescriptor(
    HTMLInputElement.prototype,
    'value',
  ).set;
  setter.call(input, value);
  input.dispatchEvent(new Event('input', { bubbles: true }));
}

async function flushUpdates() {
  await act(async () => {});
  await act(async () => {});
  await act(async () => {});
  await act(async () => {});
}

describe('interactive shell behavior', () => {
  let container;
  let root;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    global.fetch = jest.fn();
  });

  afterEach(() => {
    if (root) {
      act(() => {
        root.unmount();
      });
    }
    container.remove();
    root = null;
    jest.restoreAllMocks();
    delete global.fetch;
  });

  async function renderInteractive(ui) {
    root = createRoot(container);
    await act(async () => {
      root.render(ui);
    });
    await flushUpdates();
  }

  /**
   * feature_id: bf9f3aea6fba41339361f909678b942e
   * run_id: bf9f3aea6fba41339361f909678b942e
   * task_id: TASK-004
   * acceptance_criterion: AC-006
   * Verifies an empty task response shows the first-task prompt and a valid
   * task submission creates the first open row.
   */
  test('shows the first-task prompt and adds the first open task', async () => {
    const createdTask = {
      id: 'task-1',
      title: 'Confirm the next supply delivery',
      status: 'open',
      created_at: '2026-12-22T00:00:00Z',
      completed_at: null,
    };
    global.fetch
      .mockResolvedValueOnce(jsonResponse(AUTHENTICATED_SESSION))
      .mockResolvedValueOnce(jsonResponse([]))
      .mockResolvedValueOnce(jsonResponse(createdTask, 201))
      .mockResolvedValueOnce(jsonResponse([createdTask]));

    await renderInteractive(<App />);

    expect(container.textContent).toContain('No tasks yet');
    expect(container.textContent).toContain('Add the first task using the form above.');
    expect(container.textContent).not.toContain('Open tasks');

    await act(async () => {
      setInputValue(
        container.querySelector('input'),
        'Confirm the next supply delivery',
      );
    });
    await act(async () => {
      container
        .querySelector('.task-form')
        .dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    });
    await flushUpdates();

    expect(container.textContent).toContain('Open tasks');
    expect(container.textContent).toContain('Confirm the next supply delivery');
    expect(global.fetch.mock.calls[2]).toEqual([
      '/api/tasks',
      expect.objectContaining({
        body: JSON.stringify({ title: 'Confirm the next supply delivery' }),
        method: 'POST',
      }),
    ]);
  });

  /**
   * feature_id: bf9f3aea6fba41339361f909678b942e
   * run_id: bf9f3aea6fba41339361f909678b942e
   * task_id: TASK-004
   * acceptance_criterion: AC-006
   * Verifies empty or whitespace-only input shows the required-title error.
   */
  test('requires a non-blank task title before submitting', async () => {
    global.fetch
      .mockResolvedValueOnce(jsonResponse(AUTHENTICATED_SESSION))
      .mockResolvedValueOnce(jsonResponse([]));

    await renderInteractive(<App />);

    const input = container.querySelector('input');
    await act(async () => {
      setInputValue(input, '   ');
    });
    await act(async () => {
      container
        .querySelector('.task-form')
        .dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    });
    await flushUpdates();

    expect(container.textContent).toContain('Enter a task title.');
    expect(input.getAttribute('aria-invalid')).toBe('true');
    expect(document.activeElement).toBe(input);
    expect(global.fetch).toHaveBeenCalledTimes(2);

    await act(async () => {
      setInputValue(input, 'Restock the packing station');
    });

    expect(container.textContent).not.toContain('Enter a task title.');
    expect(input.getAttribute('aria-invalid')).toBe('false');
  });

  /**
   * feature_id: bf9f3aea6fba41339361f909678b942e
   * run_id: bf9f3aea6fba41339361f909678b942e
   * task_id: TASK-004
   * acceptance_criterion: AC-007
   * Verifies mixed task lists group completed rows below open rows and
   * completion refreshes the groups and count badges.
   */
  test('groups completed tasks below open tasks and updates counts after completion', async () => {
    const firstTask = {
      id: 'task-1',
      title: 'Confirm vendor pickup',
      status: 'open',
      created_at: '2026-12-22T00:00:00Z',
      completed_at: null,
    };
    const secondTask = {
      id: 'task-2',
      title: 'Order shipping labels',
      status: 'open',
      created_at: '2026-12-22T00:05:00Z',
      completed_at: null,
    };
    const completedTask = {
      id: 'task-3',
      title: 'Post the closing checklist',
      status: 'completed',
      created_at: '2026-12-22T00:10:00Z',
      completed_at: '2026-12-22T00:15:00Z',
    };
    global.fetch
      .mockResolvedValueOnce(jsonResponse(AUTHENTICATED_SESSION))
      .mockResolvedValueOnce(jsonResponse([firstTask, secondTask, completedTask]))
      .mockResolvedValueOnce(jsonResponse({
        ...firstTask,
        status: 'completed',
        completed_at: '2026-12-22T00:20:00Z',
      }))
      .mockResolvedValueOnce(jsonResponse([
        secondTask,
        {
          ...firstTask,
          status: 'completed',
          completed_at: '2026-12-22T00:20:00Z',
        },
        completedTask,
      ]));

    await renderInteractive(<App />);

    expect(container.textContent).toContain('Shared To-Do List');
    expect(container.textContent).toContain('Confirm vendor pickup');
    expect(container.querySelectorAll('.count-badge')[0].textContent).toBe('2');
    expect(container.querySelectorAll('.count-badge')[1].textContent).toBe('1');
    expect(container.textContent.indexOf('Open tasks')).toBeLessThan(
      container.textContent.indexOf('Completed tasks'),
    );
    expect(container.querySelector('.task-row-completed').textContent).toContain(
      'Completed',
    );

    await act(async () => {
      container.querySelector('.complete-icon-button').click();
    });
    await flushUpdates();

    expect(container.querySelectorAll('.count-badge')[0].textContent).toBe('1');
    expect(container.querySelectorAll('.count-badge')[1].textContent).toBe('2');
    expect(global.fetch.mock.calls[2][0]).toBe('/api/tasks/task-1/completion');
    expect(document.activeElement.getAttribute('aria-label')).toBe(
      'Mark complete: Order shipping labels',
    );
  });

  /**
   * feature_id: bf9f3aea6fba41339361f909678b942e
   * run_id: bf9f3aea6fba41339361f909678b942e
   * task_id: TASK-004
   * acceptance_criterion: AC-008
   * Verifies load and action failures render retryable feedback without empty
   * list copy or false success.
   */
  test('keeps loading and failure states distinct from empty data', async () => {
    const firstTask = {
      id: 'task-1',
      title: 'Confirm vendor pickup',
      status: 'open',
      created_at: '2026-12-22T00:00:00Z',
      completed_at: null,
    };
    global.fetch
      .mockResolvedValueOnce(jsonResponse(AUTHENTICATED_SESSION))
      .mockResolvedValueOnce(jsonResponse({}, 503))
      .mockResolvedValueOnce(jsonResponse([firstTask]))
      .mockResolvedValueOnce(jsonResponse({}, 503));

    await renderInteractive(<App />);

    expect(container.textContent).toContain('Tasks are temporarily unavailable.');
    expect(container.textContent).not.toContain('No tasks yet');

    await act(async () => {
      container.querySelector('.task-state button').click();
    });
    await flushUpdates();

    expect(container.textContent).toContain('Confirm vendor pickup');

    await act(async () => {
      container.querySelector('.complete-icon-button').click();
    });
    await flushUpdates();

    expect(container.textContent).toContain('The task could not be completed.');
    expect(container.textContent).not.toContain('Task completed.');
    expect(global.fetch.mock.calls[3][0]).toBe(
      '/api/tasks/task-1/completion',
    );
  });

  /**
   * feature_id: bf9f3aea6fba41339361f909678b942e
   * run_id: bf9f3aea6fba41339361f909678b942e
   * task_id: TASK-003
   * acceptance_criterion: AC-004
   * Verifies expired access clears workspace data and returns to sign-in.
   */
  test('clears task state after protected task access is rejected', async () => {
    global.fetch
      .mockResolvedValueOnce(jsonResponse(AUTHENTICATED_SESSION))
      .mockResolvedValueOnce(jsonResponse({}, 403));

    await renderInteractive(<App />);

    expect(container.textContent).toContain('Sign in');
    expect(container.textContent).toContain("Sign-in didn't succeed.");
    expect(container.textContent).not.toContain('Shared To-Do List');
  });

  /**
   * feature_id: bf9f3aea6fba41339361f909678b942e
   * run_id: bf9f3aea6fba41339361f909678b942e
   * task_id: TASK-003
   * acceptance_criterion: AC-004
   * Verifies a 503 session bootstrap shows a retryable service state.
   */
  test('retries a temporarily unavailable session bootstrap', async () => {
    global.fetch
      .mockResolvedValueOnce(jsonResponse({}, 503))
      .mockResolvedValueOnce(jsonResponse(PREVIEW_SESSION));

    await renderInteractive(<App />);

    expect(container.textContent).toContain('Service unavailable');

    await act(async () => {
      container.querySelector('.service-error button').click();
    });
    await flushUpdates();

    expect(container.textContent).toContain('Sign in');
    expect(container.querySelector('input[name="email"]')).not.toBeNull();
    expect(global.fetch).toHaveBeenCalledTimes(2);
  });

  /**
   * feature_id: bf9f3aea6fba41339361f909678b942e
   * run_id: bf9f3aea6fba41339361f909678b942e
   * task_id: TASK-003
   * acceptance_criterion: AC-005
   * Verifies preview form login exchanges credentials for a session.
   */
  test('submits isolated preview login through the backend', async () => {
    global.fetch
      .mockResolvedValueOnce(jsonResponse({ ok: true }))
      .mockResolvedValueOnce(jsonResponse(AUTHENTICATED_SESSION))
      .mockResolvedValueOnce(jsonResponse([]));

    await renderInteractive(<App initialSession={PREVIEW_SESSION} />);

    const email = container.querySelector('input[name="email"]');
    const password = container.querySelector('input[name="password"]');
    await act(async () => {
      setInputValue(email, 'owner@example.com');
      setInputValue(password, 'entered-by-user');
    });
    await act(async () => {
      container
        .querySelector('.preview-form')
        .dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    });
    await flushUpdates();

    expect(container.textContent).toContain('Shared To-Do List');
    expect(global.fetch.mock.calls[0][0]).toBe('/api/auth/preview-login');
    expect(global.fetch.mock.calls[1][0]).toBe('/api/auth/session');
  });

  /**
   * feature_id: bf9f3aea6fba41339361f909678b942e
   * run_id: bf9f3aea6fba41339361f909678b942e
   * task_id: TASK-003
   * acceptance_criterion: AC-004
   * Verifies sign-out uses the backend logout contract and clears UI state.
   */
  test('signs out through the backend logout route', async () => {
    global.fetch
      .mockResolvedValueOnce(jsonResponse([]))
      .mockResolvedValueOnce(emptyResponse());

    await renderInteractive(<App initialSession={AUTHENTICATED_SESSION} />);

    await act(async () => {
      container.querySelector('.secondary-button').click();
    });
    await flushUpdates();

    expect(global.fetch.mock.calls[1][0]).toBe('/api/auth/logout');
    expect(container.textContent).toContain('Sign in');
    expect(container.textContent).not.toContain('Sign out');
  });
});

/**
 * feature_id: bf9f3aea6fba41339361f909678b942e
 * run_id: bf9f3aea6fba41339361f909678b942e
 * task_id: TASK-003
 * acceptance_criterion: AC-004
 * Verifies work-account sign-in starts at the relative backend login route.
 */
test('starts work-account sign-in through the backend login route', () => {
  const assignedPaths = [];

  startProviderSignIn({
    assign(path) {
      assignedPaths.push(path);
    },
  });

  expect(assignedPaths).toEqual(['/api/auth/login']);
});

/**
 * feature_id: bf9f3aea6fba41339361f909678b942e
 * run_id: bf9f3aea6fba41339361f909678b942e
 * task_id: TASK-003
 * acceptance_criterion: AC-004
 * Verifies an authenticated session renders the workspace shell.
 */
test('renders the workspace when session access is authenticated', () => {
  const html = renderToStaticMarkup(
    <App
      initialSession={{
        authenticated: true,
        csrf_token: 'csrf-token',
        mode: 'hosted',
        isolated_preview: false,
      }}
    />,
  );

  expect(html).toContain('Shared To-Do List');
  expect(html).toContain('Sign out');
});

/**
 * feature_id: bf9f3aea6fba41339361f909678b942e
 * run_id: bf9f3aea6fba41339361f909678b942e
 * task_id: TASK-003
 * acceptance_criterion: AC-004
 * Verifies provider rejection renders a safe retryable sign-in error.
 */
test('renders a retryable sign-in error without raw callback data', () => {
  const html = renderToStaticMarkup(
    <App
      initialAuthMessage="Sign-in didn't succeed. Try signing in again with your work account."
      initialSession={{
        authenticated: false,
        csrf_token: null,
        mode: 'hosted',
        isolated_preview: false,
      }}
    />,
  );

  expect(html).toContain("Sign-in didn&#x27;t succeed.");
  expect(html).not.toContain('error_description');
});

/**
 * feature_id: bf9f3aea6fba41339361f909678b942e
 * run_id: bf9f3aea6fba41339361f909678b942e
 * task_id: TASK-003
 * acceptance_criterion: AC-005
 * Verifies isolated preview renders login fields without seeded credentials.
 */
test('renders preview login fields without displaying seeded credentials', () => {
  const html = renderToStaticMarkup(
    <SignIn
      authMessage=""
      headingRef={{ current: null }}
      isLeaving={false}
      isPreview
      onPreviewSubmit={() => {}}
      onProviderSignIn={() => {}}
      previewError=""
    />,
  );

  expect(html).toContain('name="email"');
  expect(html).toContain('name="password"');
  expect(html).not.toContain('SEED_ADMIN_PASSWORD');
  expect(html).not.toContain('alex.manager@example.com');
});
