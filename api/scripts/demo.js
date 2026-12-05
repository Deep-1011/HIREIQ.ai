// Loads demo data through the public API: two jobs + the 30 synthetic resumes.
//   docker compose exec api node scripts/demo.js        (or: npm run demo, with the API running)
// Options: --all  also upload the resumes to the second job (doubles parsing cost)
import fs from 'node:fs';
import path from 'node:path';

const API = process.env.DEMO_API_URL || `http://localhost:${process.env.PORT || 4000}/api`;
const DIR = process.env.DEMO_RESUMES_DIR || path.resolve('../ai/evals/data/resumes');
const all = process.argv.includes('--all');

const JOBS = [
  {
    title: 'Senior Node.js Backend Engineer',
    description:
      'Own event-driven backend services for a fintech product.\n\nYou will design APIs, run Kafka consumers in production, and model data in MongoDB.',
    mustHaveSkills: ['Node.js', 'MongoDB', 'Kafka'],
    experience: { min: 3, max: 8 },
  },
  {
    title: 'GenAI Engineer',
    description: 'Build LLM features: RAG over internal documents, evaluation pipelines and agent workflows in Python.',
    mustHaveSkills: ['Python', 'LangChain', 'RAG', 'FastAPI'],
    experience: { min: 2, max: 6 },
  },
];

async function call(p, { method = 'GET', body, token, form } = {}) {
  const res = await fetch(`${API}${p}`, {
    method,
    headers: { ...(token && { Authorization: `Bearer ${token}` }), ...(body && { 'Content-Type': 'application/json' }) },
    body: form || (body && JSON.stringify(body)),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(`${method} ${p} → ${res.status} ${JSON.stringify(data)}`);
  return data;
}

const { token } = await call('/auth/login', {
  method: 'POST',
  body: { email: 'recruiter@hireiq.dev', password: 'recruiter1234' },
});
const existing = (await call('/jobs', { token })).jobs;
const files = fs.readdirSync(DIR).filter((f) => f.endsWith('.pdf')).sort();

for (const [i, spec] of JOBS.entries()) {
  let job = existing.find((j) => j.title === spec.title);
  if (!job) job = (await call('/jobs', { method: 'POST', body: spec, token })).job;
  const shouldUpload = (i === 0 || all) && !(job.candidateCount > 0);
  if (shouldUpload) {
    for (let start = 0; start < files.length; start += 10) {
      const form = new FormData();
      for (const f of files.slice(start, start + 10)) {
        form.append('resumes', new Blob([fs.readFileSync(path.join(DIR, f))], { type: 'application/pdf' }), f);
      }
      await call(`/jobs/${job._id}/resumes`, { method: 'POST', form, token });
    }
    console.log(`Uploaded ${files.length} resumes to "${spec.title}" — parsing in the background.`);
  } else {
    console.log(`"${spec.title}" ready (${job.candidateCount ?? 0} candidates).`);
  }
}
console.log('Open http://localhost:8080 and log in as recruiter@hireiq.dev / recruiter1234');
