import { useId } from 'react';

function PlusIcon() {
  return (
    <span className="button-icon" aria-hidden="true">
      +
    </span>
  );
}

export default function TaskComposer({
  draft,
  error,
  inputRef,
  isSubmitDisabled,
  onDraftChange,
  onSubmit,
}) {
  const titleId = useId();
  const errorId = useId();

  return (
    <section className="task-composer" aria-labelledby="task-composer-heading">
      <h2 id="task-composer-heading">Add a task</h2>
      <form className="task-form" onSubmit={onSubmit}>
        <div className="field task-title-field">
          <label htmlFor={titleId}>Task title (required)</label>
          <input
            aria-describedby={error ? errorId : undefined}
            aria-invalid={error ? 'true' : 'false'}
            id={titleId}
            ref={inputRef}
            type="text"
            value={draft}
            onChange={(event) => onDraftChange(event.target.value)}
            placeholder="e.g., Confirm the next supply delivery"
          />
          {error ? (
            <p className="field-error" id={errorId}>
              {error}
            </p>
          ) : null}
        </div>
        <button
          className="primary-button task-submit-button"
          type="submit"
          disabled={isSubmitDisabled}
        >
          <PlusIcon />
          Add task
        </button>
      </form>
    </section>
  );
}
