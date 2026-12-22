import { useEffect, useRef, useState } from 'react';

import {
  TaskApiError,
  completeTask,
  createTask,
  fetchTasks,
} from '../api/tasks.js';
import TaskComposer from './TaskComposer.jsx';
import TaskSections from './TaskSections.jsx';

const AUTH_ERROR_STATUSES = [401, 403];

function isAuthError(error) {
  return (
    error instanceof TaskApiError
    && AUTH_ERROR_STATUSES.includes(error.status)
  );
}

function splitTasks(tasks) {
  return {
    openTasks: tasks.filter((task) => task.status !== 'completed'),
    completedTasks: tasks.filter((task) => task.status === 'completed'),
  };
}

function nextFocusId(openTasks, completedTaskId) {
  const completedIndex = openTasks.findIndex(
    (task) => task.id === completedTaskId,
  );
  const nextTask = (
    openTasks[completedIndex + 1] ?? openTasks[completedIndex - 1]
  );
  return nextTask?.id ?? null;
}

function appendConfirmedTask(currentTasks, createdTask) {
  if (currentTasks.some((task) => task.id === createdTask.id)) {
    return currentTasks;
  }
  return [...currentTasks, createdTask];
}

function applyCompletedTask(currentTasks, updatedTask) {
  return currentTasks.map((task) => (
    task.id === updatedTask.id ? updatedTask : task
  ));
}

export default function TaskWorkspace({ csrfToken, headingRef, onAuthDenied }) {
  const [tasks, setTasks] = useState([]);
  const [loadStatus, setLoadStatus] = useState('loading');
  const [loadError, setLoadError] = useState('');
  const [draft, setDraft] = useState('');
  const [fieldError, setFieldError] = useState('');
  const [actionError, setActionError] = useState('');
  const [statusMessage, setStatusMessage] = useState('');
  const [isCreating, setIsCreating] = useState(false);
  const [pendingTaskId, setPendingTaskId] = useState(null);
  const [focusTargetId, setFocusTargetId] = useState(null);
  const inputRef = useRef(null);
  const openHeadingRef = useRef(null);
  const actionRefs = useRef({});

  useEffect(() => {
    let isCurrent = true;
    setLoadStatus('loading');
    setLoadError('');

    fetchTasks()
      .then((nextTasks) => {
        if (!isCurrent) {
          return;
        }
        setTasks(nextTasks);
        setLoadStatus('ready');
      })
      .catch((error) => {
        if (!isCurrent) {
          return;
        }
        if (isAuthError(error)) {
          onAuthDenied();
          return;
        }
        setLoadStatus('error');
        setLoadError('Tasks are temporarily unavailable. Try again shortly.');
      });

    return () => {
      isCurrent = false;
    };
  }, [onAuthDenied]);

  useEffect(() => {
    if (focusTargetId === null) {
      return;
    }
    actionRefs.current[focusTargetId]?.focus();
    setFocusTargetId(null);
  }, [tasks, focusTargetId]);

  async function reloadTasks() {
    const nextTasks = await fetchTasks();
    setTasks(nextTasks);
    setLoadStatus('ready');
    setLoadError('');
    return nextTasks;
  }

  async function handleRecoverableRefresh() {
    try {
      await reloadTasks();
    } catch (error) {
      if (isAuthError(error)) {
        onAuthDenied();
        return;
      }
      setLoadStatus('error');
      setLoadError('Tasks are temporarily unavailable. Try again shortly.');
    }
  }

  function handleDraftChange(nextDraft) {
    setDraft(nextDraft);
    if (nextDraft.trim()) {
      setFieldError('');
    }
  }

  async function handleCreateTask(event) {
    event.preventDefault();
    if (isCreating) {
      return;
    }

    const title = draft.trim();
    if (!title) {
      setFieldError('Enter a task title.');
      inputRef.current?.focus();
      return;
    }

    setIsCreating(true);
    setActionError('');
    setStatusMessage('');
    try {
      const createdTask = await createTask(title, csrfToken);
      try {
        await reloadTasks();
      } catch (refreshError) {
        if (isAuthError(refreshError)) {
          onAuthDenied();
          return;
        }
        setTasks((currentTasks) => (
          appendConfirmedTask(currentTasks, createdTask)
        ));
        setActionError(
          'Task added, but the latest list could not be refreshed.',
        );
      }
      setDraft('');
      setStatusMessage('Task added.');
      inputRef.current?.focus();
    } catch (error) {
      if (isAuthError(error)) {
        onAuthDenied();
        return;
      }
      setActionError(
        'The task could not be added. Refreshing the list before retry.',
      );
      await handleRecoverableRefresh();
    } finally {
      setIsCreating(false);
    }
  }

  async function handleCompleteTask(taskId) {
    if (pendingTaskId !== null) {
      return;
    }

    const { openTasks } = splitTasks(tasks);
    const fallbackFocusId = nextFocusId(openTasks, taskId);
    setPendingTaskId(taskId);
    setActionError('');
    setStatusMessage('');
    try {
      const updatedTask = await completeTask(taskId, csrfToken);
      setTasks((currentTasks) => applyCompletedTask(currentTasks, updatedTask));
      let nextTasks = applyCompletedTask(tasks, updatedTask);
      try {
        nextTasks = await reloadTasks();
      } catch (refreshError) {
        if (isAuthError(refreshError)) {
          onAuthDenied();
          return;
        }
        setActionError(
          'Task completed, but the latest list could not be refreshed.',
        );
      }
      const { openTasks: nextOpenTasks } = splitTasks(nextTasks);
      setStatusMessage('Task completed.');
      if (fallbackFocusId) {
        setFocusTargetId(fallbackFocusId);
      } else if (nextOpenTasks.length === 0) {
        openHeadingRef.current?.focus();
      }
    } catch (error) {
      if (isAuthError(error)) {
        onAuthDenied();
        return;
      }
      if (error instanceof TaskApiError && error.status === 404) {
        setActionError(
          'That task is no longer available. The list was refreshed.',
        );
        await handleRecoverableRefresh();
        return;
      }
      setActionError('The task could not be completed. Try again when ready.');
    } finally {
      setPendingTaskId(null);
    }
  }

  const { openTasks, completedTasks } = splitTasks(tasks);
  const isEmpty = loadStatus === 'ready' && tasks.length === 0;

  return (
    <section className="workspace" aria-labelledby="workspace-heading">
      <div className="workspace-intro">
        <p className="eyebrow">Team workspace</p>
        <h1
          className="workspace-title"
          id="workspace-heading"
          ref={headingRef}
          tabIndex="-1"
        >
          Shared To-Do List
        </h1>
        <p className="workspace-subtitle">
          See what still needs doing and what the team has completed.
        </p>
      </div>

      <TaskComposer
        draft={draft}
        error={fieldError}
        inputRef={inputRef}
        isSubmitDisabled={isCreating || loadStatus !== 'ready'}
        onDraftChange={handleDraftChange}
        onSubmit={handleCreateTask}
      />

      <div className="task-feedback" aria-live="polite" role="status">
        {statusMessage}
      </div>
      {actionError ? (
        <div className="alert" role="alert">
          {actionError}
        </div>
      ) : null}

      {loadStatus === 'loading' ? (
        <div className="task-state" role="status">
          Loading tasks...
        </div>
      ) : null}
      {loadStatus === 'error' ? (
        <div className="task-state task-state-error" role="alert">
          <p>{loadError}</p>
          <button
            className="secondary-button"
            type="button"
            onClick={handleRecoverableRefresh}
          >
            Try again
          </button>
        </div>
      ) : null}
      {isEmpty ? (
        <div className="first-task-empty">
          <h2>No tasks yet</h2>
          <p>Add the first task using the form above.</p>
        </div>
      ) : null}
      {loadStatus === 'ready' && tasks.length > 0 ? (
        <TaskSections
          actionRefs={actionRefs}
          completedTasks={completedTasks}
          onCompleteTask={handleCompleteTask}
          openHeadingRef={openHeadingRef}
          openTasks={openTasks}
          pendingTaskId={pendingTaskId}
        />
      ) : null}
    </section>
  );
}
