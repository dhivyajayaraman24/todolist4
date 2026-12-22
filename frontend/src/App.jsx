import { useEffect, useRef, useState } from 'react';

import {
  ApiError,
  completeTask,
  createTask,
  fetchSession,
  fetchTasks,
  logoutSession,
  previewLogin,
  startProviderSignIn,
} from './api/session.js';
import Header from './components/Header.jsx';
import SignIn from './components/SignIn.jsx';
import './styles.css';

const GENERIC_SIGN_IN_ERROR =
  "Sign-in didn't succeed. Try signing in again with your work account.";
const DENIED_SIGN_IN_ERROR =
  'Only active business accounts can access the list. Try signing in again with your work account.';
const UNAVAILABLE_SIGN_IN_ERROR =
  "Sign-in didn't succeed. Try signing in again with your work account.";

function getAuthMessage(
  search = typeof window === 'undefined' ? '' : window.location.search,
) {
  const message = new URLSearchParams(search).get('message');
  if (message === 'denied') {
    return DENIED_SIGN_IN_ERROR;
  }
  if (message === 'unavailable') {
    return UNAVAILABLE_SIGN_IN_ERROR;
  }
  return null;
}

function getInitialTheme() {
  if (typeof document === 'undefined') {
    return false;
  }
  return document.documentElement.dataset.theme === 'dark';
}

function clearSessionState(setSession, setTasks, setTaskDraft) {
  setSession({
    authenticated: false,
    csrf_token: null,
    mode: 'hosted',
    isolated_preview: false,
  });
  setTasks([]);
  setTaskDraft('');
}

function Workspace({
  headingRef,
  isBusy,
  onCompleteTask,
  onCreateTask,
  taskDraft,
  taskError,
  tasks,
  setTaskDraft,
}) {
  const openCount = tasks.filter((task) => task.status !== 'completed').length;

  function handleSubmit(event) {
    event.preventDefault();
    onCreateTask();
  }

  return (
    <section className="workspace" aria-labelledby="workspace-heading">
      <div className="workspace-top">
        <div>
          <h1
            className="workspace-title"
            id="workspace-heading"
            ref={headingRef}
            tabIndex="-1"
          >
            Shared workspace
          </h1>
          <p className="workspace-subtitle">
            One active task list for the team.
          </p>
        </div>
        <span className="count-pill">
          {openCount} open
        </span>
      </div>
      <div className="task-panel">
        <form className="task-form" onSubmit={handleSubmit}>
          <label className="field">
            <span>Task title</span>
            <input
              value={taskDraft}
              onChange={(event) => setTaskDraft(event.target.value)}
              placeholder="Add a task for the team"
              required
            />
          </label>
          <button className="primary-button" type="submit" disabled={isBusy}>
            Add task
          </button>
        </form>
        {taskError ? (
          <div className="alert" role="alert">
            {taskError}
          </div>
        ) : null}
        {tasks.length === 0 ? (
          <p className="empty-state">No tasks are waiting right now.</p>
        ) : (
          <ul className="task-list">
            {tasks.map((task) => (
              <li
                className={
                  task.status === 'completed'
                    ? 'task-item task-item-completed'
                    : 'task-item'
                }
                key={task.id}
              >
                <div>
                  <p className="task-title">{task.title}</p>
                  <p className="task-meta">
                    {task.status === 'completed' ? 'Completed' : 'Open'}
                  </p>
                </div>
                {task.status === 'completed' ? null : (
                  <button
                    className="complete-button"
                    type="button"
                    disabled={isBusy}
                    onClick={() => onCompleteTask(task.id)}
                  >
                    Complete
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

export default function App({ initialSession = null, initialAuthMessage = null }) {
  const [isDark, setIsDark] = useState(getInitialTheme);
  const [sessionStatus, setSessionStatus] = useState(
    initialSession === null ? 'loading' : 'ready',
  );
  const [session, setSession] = useState(initialSession);
  const [authMessage, setAuthMessage] = useState(
    initialAuthMessage ?? getAuthMessage(),
  );
  const [isLeaving, setIsLeaving] = useState(false);
  const [isSigningOut, setIsSigningOut] = useState(false);
  const [previewError, setPreviewError] = useState('');
  const [tasks, setTasks] = useState([]);
  const [taskDraft, setTaskDraft] = useState('');
  const [taskError, setTaskError] = useState('');
  const [isTaskBusy, setIsTaskBusy] = useState(false);
  const signInHeadingRef = useRef(null);
  const workspaceHeadingRef = useRef(null);

  useEffect(() => {
    document.documentElement.dataset.theme = isDark ? 'dark' : 'light';
  }, [isDark]);

  useEffect(() => {
    if (initialSession !== null) {
      return undefined;
    }

    let isCurrent = true;
    setSessionStatus('loading');
    fetchSession()
      .then((nextSession) => {
        if (!isCurrent) {
          return;
        }
        setSession(nextSession);
        setSessionStatus('ready');
      })
      .catch((error) => {
        if (!isCurrent) {
          return;
        }
        setSessionStatus(
          error instanceof ApiError && error.status === 503
            ? 'service-error'
            : 'ready',
        );
        setSession({
          authenticated: false,
          csrf_token: null,
          mode: 'hosted',
          isolated_preview: false,
        });
      });
    return () => {
      isCurrent = false;
    };
  }, [initialSession]);

  useEffect(() => {
    if (sessionStatus !== 'ready') {
      return;
    }
    if (session?.authenticated) {
      workspaceHeadingRef.current?.focus();
      return;
    }
    signInHeadingRef.current?.focus();
  }, [session?.authenticated, sessionStatus]);

  useEffect(() => {
    if (!session?.authenticated) {
      setTasks([]);
      setTaskDraft('');
      return undefined;
    }

    let isCurrent = true;
    setTaskError('');
    fetchTasks()
      .then((nextTasks) => {
        if (isCurrent) {
          setTasks(nextTasks);
        }
      })
      .catch((error) => {
        if (!isCurrent) {
          return;
        }
        if (error instanceof ApiError && [401, 403].includes(error.status)) {
          clearSessionState(setSession, setTasks, setTaskDraft);
          setAuthMessage(GENERIC_SIGN_IN_ERROR);
          return;
        }
        setTaskError('Tasks are temporarily unavailable. Try again shortly.');
      });

    return () => {
      isCurrent = false;
    };
  }, [session?.authenticated]);

  function handleProviderSignIn() {
    setIsLeaving(true);
    setAuthMessage('');
    startProviderSignIn();
  }

  async function handlePreviewSubmit(credentials) {
    setIsLeaving(true);
    setPreviewError('');
    try {
      await previewLogin(credentials);
      const nextSession = await fetchSession();
      setSession(nextSession);
      setAuthMessage('');
    } catch {
      setPreviewError(GENERIC_SIGN_IN_ERROR);
    } finally {
      setIsLeaving(false);
    }
  }

  async function handleSignOut() {
    setIsSigningOut(true);
    try {
      await logoutSession(session?.csrf_token);
    } catch (error) {
      if (!(error instanceof ApiError) || ![401, 403].includes(error.status)) {
        setTaskError('Sign out is temporarily unavailable. Try again shortly.');
        return;
      }
    } finally {
      setIsSigningOut(false);
    }
    clearSessionState(setSession, setTasks, setTaskDraft);
  }

  async function handleCreateTask() {
    const title = taskDraft.trim();
    if (!title) {
      return;
    }
    setIsTaskBusy(true);
    setTaskError('');
    try {
      const task = await createTask(title, session?.csrf_token);
      setTasks((currentTasks) => [...currentTasks, task]);
      setTaskDraft('');
    } catch (error) {
      if (error instanceof ApiError && [401, 403].includes(error.status)) {
        clearSessionState(setSession, setTasks, setTaskDraft);
        setAuthMessage(GENERIC_SIGN_IN_ERROR);
        return;
      }
      setTaskError('The task could not be added. Try again shortly.');
    } finally {
      setIsTaskBusy(false);
    }
  }

  async function handleCompleteTask(taskId) {
    setIsTaskBusy(true);
    setTaskError('');
    try {
      const updatedTask = await completeTask(taskId, session?.csrf_token);
      setTasks((currentTasks) => currentTasks.map((task) => (
        task.id === updatedTask.id ? updatedTask : task
      )));
    } catch (error) {
      if (error instanceof ApiError && [401, 403].includes(error.status)) {
        clearSessionState(setSession, setTasks, setTaskDraft);
        setAuthMessage(GENERIC_SIGN_IN_ERROR);
        return;
      }
      setTaskError('The task could not be completed. Try again shortly.');
    } finally {
      setIsTaskBusy(false);
    }
  }

  function retrySession() {
    setSessionStatus('loading');
    fetchSession()
      .then((nextSession) => {
        setSession(nextSession);
        setSessionStatus('ready');
      })
      .catch((error) => {
        setSessionStatus(
          error instanceof ApiError && error.status === 503
            ? 'service-error'
            : 'ready',
        );
      });
  }

  const isSignedIn = Boolean(session?.authenticated);

  return (
    <div className="app">
      <Header
        isDark={isDark}
        isSignedIn={isSignedIn}
        isSigningOut={isSigningOut}
        onSignOut={handleSignOut}
        onToggleTheme={() => setIsDark((current) => !current)}
      />
      <main className="main shell" id="main-content">
        {sessionStatus === 'loading' ? (
          <div className="loading-screen" role="status">
            Loading...
          </div>
        ) : null}
        {sessionStatus === 'service-error' ? (
          <section className="service-error" aria-labelledby="service-error-heading">
            <h1 id="service-error-heading">Service unavailable</h1>
            <p className="status-message">
              We could not verify access right now.
            </p>
            <button className="primary-button" type="button" onClick={retrySession}>
              Try again
            </button>
          </section>
        ) : null}
        {sessionStatus === 'ready' && isSignedIn ? (
          <Workspace
            headingRef={workspaceHeadingRef}
            isBusy={isTaskBusy}
            onCompleteTask={handleCompleteTask}
            onCreateTask={handleCreateTask}
            setTaskDraft={setTaskDraft}
            taskDraft={taskDraft}
            taskError={taskError}
            tasks={tasks}
          />
        ) : null}
        {sessionStatus === 'ready' && !isSignedIn ? (
          <SignIn
            authMessage={authMessage}
            headingRef={signInHeadingRef}
            isLeaving={isLeaving}
            isPreview={Boolean(session?.isolated_preview)}
            onPreviewSubmit={handlePreviewSubmit}
            onProviderSignIn={handleProviderSignIn}
            previewError={previewError}
          />
        ) : null}
      </main>
    </div>
  );
}
