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
   * task_id: TASK-003
   * acceptance_criterion: AC-004
   * Verifies authenticated access loads and updates the shared workspace.
   */
  test('loads tasks and applies workspace task updates', async () => {
    const firstTask = {
      id: 'task-1',
      title: 'Confirm vendor pickup',
      status: 'open',
      created_at: '2026-12-22T00:00:00Z',
      completed_at: null,
    };
    const createdTask = {
      id: 'task-2',
      title: 'Order shipping labels',
      status: 'open',
      created_at: '2026-12-22T00:05:00Z',
      completed_at: null,
    };
    global.fetch
      .mockResolvedValueOnce(jsonResponse(AUTHENTICATED_SESSION))
      .mockResolvedValueOnce(jsonResponse([firstTask]))
      .mockResolvedValueOnce(jsonResponse(createdTask, 201))
      .mockResolvedValueOnce(
        jsonResponse({
          ...firstTask,
          status: 'completed',
          completed_at: '2026-12-22T00:10:00Z',
        }),
      );

    await renderInteractive(<App />);

    expect(container.textContent).toContain('Shared workspace');
    expect(container.textContent).toContain('Confirm vendor pickup');

    await act(async () => {
      setInputValue(container.querySelector('input'), 'Order shipping labels');
    });
    await act(async () => {
      container
        .querySelector('.task-form')
        .dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    });
    await flushUpdates();

    expect(container.textContent).toContain('Order shipping labels');
    expect(global.fetch.mock.calls[2][0]).toBe('/api/tasks');

    await act(async () => {
      container.querySelector('.complete-button').click();
    });
    await flushUpdates();

    expect(container.textContent).toContain('Completed');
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
    expect(container.textContent).not.toContain('Shared workspace');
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

    expect(container.textContent).toContain('Shared workspace');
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

  expect(html).toContain('Shared workspace');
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
