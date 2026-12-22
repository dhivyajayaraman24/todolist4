function ListMark() {
  return (
    <span className="brand-mark" aria-hidden="true">
      <span />
      <span />
      <span />
    </span>
  );
}

export default function Header({
  isSignedIn,
  isDark,
  isSigningOut,
  onSignOut,
  onToggleTheme,
}) {
  const themeLabel = isDark ? 'Switch to light theme' : 'Switch to dark theme';

  return (
    <header className="site-header">
      <a className="skip-link" href="#main-content">
        Skip to main
      </a>
      <div className="shell header-shell">
        <a className="brand" href="/" aria-label="Shared To-Do List home">
          <ListMark />
          <span>Shared To-Do List</span>
        </a>
        <nav className="header-actions" aria-label="Account and display">
          <button
            className="icon-button"
            type="button"
            aria-label={themeLabel}
            aria-pressed={isDark}
            title={themeLabel}
            onClick={onToggleTheme}
          >
            <span aria-hidden="true">{isDark ? '☀' : '☾'}</span>
          </button>
          {isSignedIn ? (
            <button
              className="secondary-button"
              type="button"
              disabled={isSigningOut}
              onClick={onSignOut}
            >
              {isSigningOut ? 'Signing out...' : 'Sign out'}
            </button>
          ) : null}
        </nav>
      </div>
    </header>
  );
}
