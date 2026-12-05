import { auth, clearSession } from './auth.js';
import { router } from '../router.js';

const BASE = import.meta.env.VITE_API_URL || '/api';

export async function api(path, { method = 'GET', body, form } = {}) {
  const headers = {};
  if (auth.token) headers.Authorization = `Bearer ${auth.token}`;
  if (body) headers['Content-Type'] = 'application/json';
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers,
    body: form || (body ? JSON.stringify(body) : undefined),
  });
  if (res.status === 401 && auth.token) {
    clearSession();
    router.push({ name: 'login' });
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const details = data.details ? Object.entries(data.details).map(([k, v]) => `${k}: ${v.join(', ')}`).join('; ') : '';
    throw new Error([data.error || `Request failed (${res.status})`, details].filter(Boolean).join(' – '));
  }
  return data;
}

// Fetches a resume with the auth header and opens it in a new tab.
export async function openResume(candidateId) {
  const res = await fetch(`${BASE}/candidates/${candidateId}/resume`, {
    headers: { Authorization: `Bearer ${auth.token}` },
  });
  if (!res.ok) throw new Error('Could not open resume');
  const url = URL.createObjectURL(await res.blob());
  window.open(url, '_blank');
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

// POST that reads a Server-Sent Events response. Calls onEvent(name, data) for each event.
export async function streamSSE(path, body, onEvent, { signal } = {}) {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${auth.token}` },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let sep;
    while ((sep = buffer.indexOf('\n\n')) !== -1) {
      const raw = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);
      const event = /^event: (.*)$/m.exec(raw)?.[1] || 'message';
      const data = /^data: (.*)$/m.exec(raw)?.[1];
      onEvent(event, data ? JSON.parse(data) : null);
    }
  }
}
