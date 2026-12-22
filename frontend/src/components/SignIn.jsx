import { useId, useState } from 'react';

function ChecklistArt() {
  return (
    <div className="checklist-art" aria-hidden="true">
      <div className="art-card">
        <span />
        <span />
        <span />
      </div>
      <div className="art-card art-card-offset">
        <span />
        <span />
      </div>
    </div>
  );
}

export default function SignIn({
  authMessage,
  headingRef,
  isLeaving,
  isPreview,
  onPreviewSubmit,
  onProviderSignIn,
  previewError,
}) {
  const emailId = useId();
  const passwordId = useId();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');

  function handlePreviewSubmit(event) {
    event.preventDefault();
    onPreviewSubmit({ email, password });
  }

  return (
    <section className="signin-wrap" aria-labelledby="signin-heading">
      <div className="signin-card">
        <div className="feature-panel">
          <p className="eyebrow">Team workspace</p>
          <h2>One list for the whole team.</h2>
          <ChecklistArt />
        </div>
        <div className="signin-pane">
          <div className="briefcase-mark" aria-hidden="true">
            <span />
          </div>
          <p className="eyebrow">Work account access</p>
          <h1 id="signin-heading" ref={headingRef} tabIndex="-1">
            Sign in
          </h1>
          <p className="signin-copy">
            Use your existing work account to open the shared task list.
          </p>
          {authMessage ? (
            <div className="alert" role="alert">
              {authMessage}
            </div>
          ) : null}
          {previewError ? (
            <div className="alert" role="alert">
              {previewError}
            </div>
          ) : null}
          {isPreview ? (
            <form className="preview-form" onSubmit={handlePreviewSubmit}>
              <div className="field">
                <label htmlFor={emailId}>Email</label>
                <input
                  id={emailId}
                  name="email"
                  type="email"
                  autoComplete="username"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor={passwordId}>Password</label>
                <input
                  id={passwordId}
                  name="password"
                  type="password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  required
                />
              </div>
              <button className="primary-button" type="submit" disabled={isLeaving}>
                {isLeaving ? 'Signing in…' : 'Sign in with work account'}
              </button>
            </form>
          ) : (
            <button
              className="primary-button"
              type="button"
              disabled={isLeaving}
              onClick={onProviderSignIn}
            >
              {isLeaving ? 'Signing in…' : 'Sign in with work account'}
            </button>
          )}
          <p className="lock-note">
            <span aria-hidden="true">▣</span>
            Only active business accounts can access the list.
          </p>
        </div>
      </div>
    </section>
  );
}
