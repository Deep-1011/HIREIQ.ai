// Client for the Python AI service. All calls carry the shared service key.
import fs from 'node:fs/promises';
import { config } from '../config.js';
import { HttpError } from '../middleware/errors.js';

const headers = (extra = {}) => ({ 'x-service-key': config.serviceKey, ...extra });

async function call(path, { method = 'POST', body, timeoutMs = 120_000 } = {}) {
  let res;
  try {
    res = await fetch(`${config.aiUrl}${path}`, {
      method,
      headers: headers(body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      body: body instanceof FormData ? body : body && JSON.stringify(body),
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch (e) {
    throw new HttpError(503, `AI service unavailable: ${e.message}`);
  }
  if (!res.ok) {
    const detail = await res.json().then((d) => d.detail, () => res.statusText);
    const err = new HttpError(res.status >= 500 ? 502 : res.status, `AI service: ${JSON.stringify(detail)}`);
    err.retryable = res.status >= 500 || res.status === 429;
    throw err;
  }
  return res;
}

export async function parseResume(candidateId, filePath, filename) {
  const form = new FormData();
  form.append('candidate_id', String(candidateId));
  form.append('file', new Blob([await fs.readFile(filePath)], { type: 'application/pdf' }), filename);
  return (await call('/parse-resume', { body: form, timeoutMs: 300_000 })).json();
}

export async function indexCandidate(payload) {
  return (await call('/index-candidate', { body: payload })).json();
}

export async function deleteCandidateIndex(candidateId) {
  await call(`/candidates/${candidateId}`, { method: 'DELETE' }).catch(() => {});
}

// Returns the raw streaming Response so the route can pipe Server-Sent Events to the browser.
export function askStream(jobId, question) {
  return call('/ask', { body: { job_id: String(jobId), question }, timeoutMs: 300_000 });
}

export async function startScreening(jobId) {
  return (await call('/agent/screenings', { body: { job_id: String(jobId) } })).json();
}

export async function getScreening(threadId) {
  return (await call(`/agent/screenings/${encodeURIComponent(threadId)}`, { method: 'GET' })).json();
}

export async function resumeScreening(threadId, decisions) {
  return (await call(`/agent/screenings/${encodeURIComponent(threadId)}/resume`, { body: { decisions } })).json();
}
