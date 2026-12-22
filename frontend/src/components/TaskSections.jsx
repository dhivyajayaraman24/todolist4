function CheckIcon() {
  return (
    <span className="task-check" aria-hidden="true">
      ✓
    </span>
  );
}

function CompleteIcon() {
  return (
    <span className="button-icon" aria-hidden="true">
      ✓
    </span>
  );
}

function TaskRow({
  actionRef,
  isPending,
  onCompleteTask,
  task,
}) {
  if (task.status === 'completed') {
    return (
      <li className="task-row task-row-completed">
        <CheckIcon />
        <span className="task-row-title">{task.title}</span>
        <span className="task-tag">Completed</span>
      </li>
    );
  }

  return (
    <li className="task-row">
      <button
        aria-label={`Mark complete: ${task.title}`}
        className="complete-icon-button"
        type="button"
        disabled={isPending}
        ref={actionRef}
        onClick={() => onCompleteTask(task.id)}
      >
        <CompleteIcon />
      </button>
      <span className="task-row-title">{task.title}</span>
    </li>
  );
}

function TaskGroup({
  actionRefs,
  count,
  emptyCopy,
  headingId,
  headingRef,
  onCompleteTask,
  pendingTaskId,
  tasks,
  title,
}) {
  return (
    <section className="task-section" aria-labelledby={headingId}>
      <div className="task-section-heading">
        <h2 id={headingId} ref={headingRef} tabIndex={headingRef ? '-1' : undefined}>
          {title}
        </h2>
        <span className="count-badge">{count}</span>
      </div>
      {tasks.length === 0 ? (
        <p className="section-empty">{emptyCopy}</p>
      ) : (
        <ul className="task-list">
          {tasks.map((task) => (
            <TaskRow
              actionRef={(node) => {
                if (actionRefs) {
                  actionRefs.current[task.id] = node;
                }
              }}
              isPending={pendingTaskId === task.id}
              key={task.id}
              onCompleteTask={onCompleteTask}
              task={task}
            />
          ))}
        </ul>
      )}
    </section>
  );
}

export default function TaskSections({
  actionRefs,
  completedTasks,
  onCompleteTask,
  openHeadingRef,
  openTasks,
  pendingTaskId,
}) {
  return (
    <div className="task-sections">
      <TaskGroup
        actionRefs={actionRefs}
        count={openTasks.length}
        emptyCopy="No open tasks."
        headingId="open-tasks-heading"
        headingRef={openHeadingRef}
        onCompleteTask={onCompleteTask}
        pendingTaskId={pendingTaskId}
        tasks={openTasks}
        title="Open tasks"
      />
      <TaskGroup
        count={completedTasks.length}
        emptyCopy="No completed tasks yet."
        headingId="completed-tasks-heading"
        onCompleteTask={onCompleteTask}
        pendingTaskId={pendingTaskId}
        tasks={completedTasks}
        title="Completed tasks"
      />
    </div>
  );
}
