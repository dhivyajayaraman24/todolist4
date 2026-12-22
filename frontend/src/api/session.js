export const AUTH_LOGIN_PATH = '/api/auth/login';

export class ApiError extends Error {
  constructor(message, { status, code } = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
}

async function parseJson(response) {
  if (response.status === 204) {
    return null;
  }
  return response.json();
}

async function request(path, options = {}) {
  const { csrfToken, headers, ...fetchOptions } = options;
  const response = await fetch(path, {
    credentials: 'same-origin',
    headers: {
      Accept: 'application/json',
      ...(fetchOptions.body ? { 'Content-Type': 'application/json' } : {}),
      ...(csrfToken ? { 'X-CSRF-Token': csrfToken } : {}),
      ...headers,
    },
    ...fetchOptions,
  });

  if (!response.ok) {
    throw new ApiError('Request failed.', {
      status: response.status,
      code: response.status === 503 ? 'service_unavailable' : 'request_failed',
    });
  }

  return parseJson(response);
}

export function startProviderSignIn(locationTarget = window.location) {
  locationTarget.assign(AUTH_LOGIN_PATH);
}

export async function fetchSession() {
  return request('/api/auth/session');
}

export async function previewLogin({ email, password }) {
  return request('/api/auth/preview-login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  });
}

export async function logoutSession(csrfToken) {
  return request('/api/auth/logout', {
    method: 'POST',
    csrfToken,
  });
}

export async function fetchTasks() {
  return request('/api/tasks');
}

export async function createTask(title, csrfToken) {
  return request('/api/tasks', {
    method: 'POST',
    body: JSON.stringify({ title }),
    csrfToken,
  });
}

export async function completeTask(taskId, csrfToken) {
  return request(`/api/tasks/${taskId}/completion`, {
    method: 'PUT',
    csrfToken,
  });
}
