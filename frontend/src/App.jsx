import { useCallback, useEffect, useRef, useState } from 'react';

import {
  ApiError,
  fetchSession,
  logoutSession,
  previewLogin,
  startProviderSignIn,
} from './api/session.js';
import Header from './components/Header.jsx';
import SignIn from './components/SignIn.jsx';
import TaskWorkspace from './components/TaskWorkspace.jsx';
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

function clearSessionState(setSession) {
  setSession({
    authenticated: false,
    csrf_token: null,
    mode: 'hosted',
    isolated_preview: false,
  });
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
  const [appMessage, setAppMessage] = useState('');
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

  const handleTaskAuthDenied = useCallback(() => {
    clearSessionState(setSession);
    setAuthMessage(GENERIC_SIGN_IN_ERROR);
  }, []);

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
      setAppMessage('');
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
        setAppMessage('Sign out is temporarily unavailable. Try again shortly.');
        return;
      }
    } finally {
      setIsSigningOut(false);
    }
    clearSessionState(setSession);
    setAppMessage('');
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
          <>
            {appMessage ? (
              <div className="alert" role="alert">
                {appMessage}
              </div>
            ) : null}
            <TaskWorkspace
              csrfToken={session?.csrf_token}
              headingRef={workspaceHeadingRef}
              onAuthDenied={handleTaskAuthDenied}
            />
          </>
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
