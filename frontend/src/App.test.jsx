import { renderToStaticMarkup } from 'react-dom/server';

import App from './App.jsx';

/**
 * feature_id: 5109b88d7dcc48cdb98d5286f458b5cc
 * run_id: 5109b88d7dcc48cdb98d5286f458b5cc
 * task_id: TASK-001
 * acceptance_criterion: AC-001
 * Verifies the preview root renders the Shared To-Do List shell.
 */
test('renders the shared to-do list shell', () => {
  const html = renderToStaticMarkup(<App />);

  expect(html).toContain('Shared To-Do List');
});
