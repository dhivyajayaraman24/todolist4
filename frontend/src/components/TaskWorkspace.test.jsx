import { act } from 'react';
import { createRoot } from 'react-dom/client';

import {
  completeTask,
  createTask,
  fetchTasks,
} from '../api/tasks.js';
import TaskWorkspace from './TaskWorkspace.jsx';

jest.mock('../api/tasks.js', () => {
  class TaskApiError extends Error {
    constructor(message, { status, code } = {}) {
      super(message);
      this.name = 'TaskApiError';
      this.status = status;
      this.code = code;
    }
  }

  return {
    TaskApiError,
    completeTask: jest.fn(),
    createTask: jest.fn(),
    fetchTasks: jest.fn(),
  };
});

globalThis.IS_REACT_ACT_ENVIRONMENT = true;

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

describe('TaskWorkspace contract behavior', () => {
  let container;
  let root;
  let onAuthDenied;

  beforeEach(() => {
    container = document.createElement('div');
    document.body.appendChild(container);
    onAuthDenied = jest.fn();
  });

  afterEach(() => {
    if (root) {
      act(() => {
        root.unmount();
      });
    }
    container.remove();
    root = null;
    jest.clearAllMocks();
  });

  async function renderWorkspace() {
    root = createRoot(container);
    await act(async () => {
      root.render(
        <TaskWorkspace
          csrfToken="csrf-token"
          headingRef={{ current: null }}
          onAuthDenied={onAuthDenied}
        />,
      );
    });
    await flushUpdates();
  }

  /**
   * feature_id: bf9f3aea6fba41339361f909678b942e
   * run_id: bf9f3aea6fba41339361f909678b942e
   * task_id: TASK-005
   * acceptance_criterion: AC-009
   * Verifies loading failure is retryable and an empty payload shows the
   * first-task state only after a successful reload.
   */
  test('retries loading before rendering the empty workspace state', async () => {
    fetchTasks
      .mockRejectedValueOnce(new Error('temporary outage'))
      .mockResolvedValueOnce([]);

    await renderWorkspace();

    expect(container.querySelector('[role="alert"]').textContent).toContain(
      'Tasks are temporarily unavailable.',
    );
    expect(container.textContent).not.toContain('No tasks yet');

    await act(async () => {
      container.querySelector('.task-state button').click();
    });
    await flushUpdates();

    expect(fetchTasks).toHaveBeenCalledTimes(2);
    expect(container.textContent).toContain('No tasks yet');
    expect(container.textContent).toContain('Add the first task');
  });

  /**
   * feature_id: bf9f3aea6fba41339361f909678b942e
   * run_id: bf9f3aea6fba41339361f909678b942e
   * task_id: TASK-005
   * acceptance_criterion: AC-009
   * Verifies form submission trims valid titles and blocks blank keyboard
   * submissions with accessible validation feedback.
   */
  test('validates blank submit and trims task creation payload', async () => {
    const createdTask = {
      id: 'task-1',
      title: 'Order counter receipt rolls',
      status: 'open',
    };
    fetchTasks.mockResolvedValueOnce([]).mockResolvedValueOnce([createdTask]);
    createTask.mockResolvedValueOnce(createdTask);

    await renderWorkspace();

    const input = container.querySelector('input');
    await act(async () => {
      setInputValue(input, '   ');
      container
        .querySelector('form')
        .dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    });
    await flushUpdates();

    expect(container.textContent).toContain('Enter a task title.');
    expect(input.getAttribute('aria-invalid')).toBe('true');
    expect(document.activeElement).toBe(input);
    expect(createTask).not.toHaveBeenCalled();

    await act(async () => {
      setInputValue(input, '  Order counter receipt rolls  ');
      container
        .querySelector('form')
        .dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    });
    await flushUpdates();

    expect(createTask).toHaveBeenCalledWith(
      'Order counter receipt rolls',
      'csrf-token',
    );
    expect(container.querySelector('[role="status"]').textContent).toContain(
      'Task added.',
    );
    expect(document.activeElement).toBe(input);
  });

  /**
   * feature_id: bf9f3aea6fba41339361f909678b942e
   * run_id: bf9f3aea6fba41339361f909678b942e
   * task_id: TASK-005
   * acceptance_criterion: AC-009
   * Verifies completion mutates the UI, announces status and moves focus to
   * the next actionable open task.
   */
  test('announces completion and focuses the next open task action', async () => {
    const firstTask = {
      id: 'task-1',
      title: 'Confirm lobby sign placement',
      status: 'open',
    };
    const secondTask = {
      id: 'task-2',
      title: 'Print weekend schedule',
      status: 'open',
    };
    const completedTask = { ...firstTask, status: 'completed' };
    fetchTasks
      .mockResolvedValueOnce([firstTask, secondTask])
      .mockResolvedValueOnce([secondTask, completedTask]);
    completeTask.mockResolvedValueOnce(completedTask);

    await renderWorkspace();

    await act(async () => {
      container.querySelector('.complete-icon-button').click();
    });
    await flushUpdates();

    expect(completeTask).toHaveBeenCalledWith('task-1', 'csrf-token');
    expect(container.querySelector('[role="status"]').textContent).toContain(
      'Task completed.',
    );
    expect(container.querySelectorAll('.count-badge')[0].textContent).toBe('1');
    expect(container.querySelectorAll('.count-badge')[1].textContent).toBe('1');
    expect(document.activeElement.getAttribute('aria-label')).toBe(
      'Mark complete: Print weekend schedule',
    );
  });
});
