// End-to-end smoke test against a running stack (docker compose up):
// login → create job → upload 5 resumes → wait for parsing → ask (RAG) → screen → approve → shortlist.
//   node scripts/smoke.mjs [baseUrl]      default http://localhost:8080/api
import fs from 'node:fs';
import path from 'node:path';

const API = process.argv[2] || 'http://localhost:8080/api';
const DIR = path.resolve('ai/evals/data/resumes');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let token;

async function call(p, { method = 'GET', body, form } = {}) {
  const res = await fetch(`${API}${p}`, {
    method,
    headers: { ...(token && { Authorization: `Bearer ${token}` }), ...(body && { 'Content-Type': 'application/json' }) },
    body: form || (body && JSON.stringify(body)),
  });
  const text = await res.text();
  if (!res.ok) throw new Error(`${method} ${p} → ${res.status} ${text}`);
  return res.headers.get('content-type')?.includes('json') ? JSON.parse(text) : text;
}

async function until(label, fn, timeoutMs = 300_000) {
  const end = Date.now() + timeoutMs;
  for (;;) {
    const v = await fn();
    if (v) return v;
    if (Date.now() > end) throw new Error(`Timed out waiting for ${label}`);
    await sleep(2000);
  }
}

const step = (msg) => console.log(`✓ ${msg}`);

({ token } = await call('/auth/login', { method: 'POST', body: { email: 'recruiter@hireiq.dev', password: 'recruiter1234' } }));
step('logged in');

const { job } = await call('/jobs', {
  method: 'POST',
  body: { title: `Smoke ${Date.now()}`, description: 'Node.js, MongoDB, Kafka backend role', mustHaveSkills: ['Node.js', 'MongoDB', 'Kafka'], experience: { min: 3, max: 8 } },
});
step(`created job ${job._id}`);

const form = new FormData();
for (const f of fs.readdirSync(DIR).sort().slice(0, 5)) {
  form.append('resumes', new Blob([fs.readFileSync(path.join(DIR, f))], { type: 'application/pdf' }), f);
}
await call(`/jobs/${job._id}/resumes`, { method: 'POST', form });
step('uploaded 5 resumes');

const parsed = await until('parsing', async () => {
  const { candidates } = await call(`/jobs/${job._id}/candidates`);
  const failed = candidates.filter((c) => c.status === 'failed');
  if (failed.length) throw new Error(`parse failed: ${failed.map((c) => c.error).join('; ')}`);
  return candidates.every((c) => c.status === 'parsed') && candidates;
});
step(`parsed 5 resumes: ${parsed.map((c) => `${c.name} (${c.parsed.skills.length} skills)`).join(', ')}`);

const sse = await call(`/jobs/${job._id}/ask`, { method: 'POST', body: { question: 'Who knows Kafka?' } });
if (!sse.includes('event: sources') || !sse.includes('event: done') || sse.includes('event: error')) throw new Error(`bad SSE: ${sse.slice(0, 500)}`);
step('RAG /ask streamed an answer with sources');

let s = await call(`/jobs/${job._id}/screenings`, { method: 'POST' });
s = await until('screening', async () => {
  const cur = await call(`/jobs/${job._id}/screenings/${s.thread_id}`);
  if (cur.status === 'failed') throw new Error(cur.error);
  return cur.status === 'awaiting_review' && cur;
});
step(`agent ranked ${s.ranked.length}: ${s.ranked.map((r) => `${r.name}=${r.score}`).join(', ')}`);

const top = s.ranked[0].candidate_id;
await call(`/jobs/${job._id}/screenings/${s.thread_id}/review`, { method: 'POST', body: { decisions: { [top]: 'approve' } } });
await until('shortlist save', async () => (await call(`/jobs/${job._id}/screenings/${s.thread_id}`)).status === 'completed');
const { applications } = await call(`/jobs/${job._id}/shortlist`);
const approved = applications.filter((a) => a.stage === 'shortlisted');
if (approved.length !== 1 || String(approved[0].candidate._id) !== top) throw new Error('shortlist not saved');
step(`shortlist saved via MCP: ${approved[0].candidate.name}`);

const stats = await call('/stats/llm');
step(`LLM usage logged: ${stats.byPurpose.map((p) => `${p.purpose}×${p.calls}`).join(', ') || 'none (fake provider)'}`);
console.log('\nSmoke test passed.');
