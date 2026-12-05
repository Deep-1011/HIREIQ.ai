// Week 2-4 Node pieces with the AI service mocked: queue worker logic, internal routes, proxies.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { jest } from '@jest/globals';
import mongoose from 'mongoose';
import request from 'supertest';
import { MongoMemoryServer } from 'mongodb-memory-server';

process.env.NODE_ENV = 'test';
process.env.QUEUE_DRIVER = 'memory';
process.env.SERVICE_KEY = 'svc';
process.env.UPLOAD_DIR = fs.mkdtempSync(path.join(os.tmpdir(), 'hireiq-ai-'));

const { createApp } = await import('../src/app.js');
const { processCandidate } = await import('../src/parsing.js');
const { Candidate } = await import('../src/models/Candidate.js');
const { Application } = await import('../src/models/Application.js');
const { LlmCall } = await import('../src/models/LlmCall.js');

const pdf = Buffer.from('%PDF-1.4\n% test\n%%EOF\n');
const svc = { 'x-service-key': 'svc' };
let mongo;
let app;
let auth;
let jobId;
let candidateIds;
const realFetch = global.fetch;

const json = (body, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

const parsedResume = {
  parsed: { name: 'Asha Verma', email: 'asha@example.com', skills: ['Node.js', 'Kafka'], years_exp: 5 },
  text: 'Asha Verma\nSkills\nNode.js, Kafka',
  pages: 1,
  guardrails: { injection_detected: true, matches: ['ignore all previous instructions'] },
  usage: {},
};

beforeAll(async () => {
  mongo = await MongoMemoryServer.create();
  await mongoose.connect(mongo.getUri());
  app = createApp();
  const reg = await request(app).post('/api/auth/register').send({ name: 'R', email: 'r@x.com', password: 'password123' });
  auth = { Authorization: `Bearer ${reg.body.token}` };
  const job = await request(app).post('/api/jobs').set(auth).send({
    title: 'Node dev', description: 'x', mustHaveSkills: ['Node.js'], experience: { min: 2, max: 6 },
  });
  jobId = job.body.job._id;
  const up = await request(app).post(`/api/jobs/${jobId}/resumes`).set(auth)
    .attach('resumes', pdf, { filename: 'a.pdf', contentType: 'application/pdf' })
    .attach('resumes', pdf, { filename: 'b.pdf', contentType: 'application/pdf' });
  candidateIds = up.body.candidates.map((c) => c._id);
});

afterEach(() => {
  global.fetch = realFetch;
});

afterAll(async () => {
  await mongoose.disconnect();
  await mongo.stop();
  fs.rmSync(process.env.UPLOAD_DIR, { recursive: true, force: true });
});

test('worker parses, stores and indexes a resume', async () => {
  const calls = [];
  global.fetch = jest.fn(async (url, opts) => {
    calls.push([String(url), opts.headers['x-service-key']]);
    if (String(url).endsWith('/parse-resume')) return json(parsedResume);
    if (String(url).endsWith('/index-candidate')) {
      const body = JSON.parse(opts.body);
      expect(body.job_ids).toEqual([jobId]);
      return json({ chunks: 4, sections: ['profile', 'skills'] });
    }
    throw new Error(`unexpected ${url}`);
  });
  expect(await processCandidate(candidateIds[0])).toEqual({ ok: true });
  const c = await Candidate.findById(candidateIds[0]).select('+text');
  expect(c.status).toBe('parsed');
  expect(c.name).toBe('Asha Verma');
  expect(c.parsed.skills).toContain('Kafka');
  expect(c.guardrails.injectionDetected).toBe(true);
  expect(c.indexedChunks).toBe(4);
  expect(c.text).toMatch(/Kafka/);
  expect(calls.every(([, key]) => key === 'svc')).toBe(true);
});

test('worker retries server errors and fails fast on bad PDFs', async () => {
  global.fetch = jest.fn(async () => json({ detail: 'boom' }, 502));
  await expect(processCandidate(candidateIds[1], { attempt: 1, maxAttempts: 3 })).rejects.toThrow(/AI service/);
  expect((await Candidate.findById(candidateIds[1])).status).toBe('uploaded');

  global.fetch = jest.fn(async () => json({ detail: 'PDF has no extractable text' }, 422));
  expect(await processCandidate(candidateIds[1], { attempt: 1, maxAttempts: 3 })).toHaveProperty('failed');
  const c = await Candidate.findById(candidateIds[1]);
  expect(c.status).toBe('failed');
  expect(c.error).toMatch(/extractable/);
});

test('candidate list shows parse status for live polling', async () => {
  const res = await request(app).get(`/api/jobs/${jobId}/candidates`).set(auth);
  const statuses = Object.fromEntries(res.body.candidates.map((c) => [c._id, c.status]));
  expect(statuses[candidateIds[0]]).toBe('parsed');
  expect(statuses[candidateIds[1]]).toBe('failed');
});

test('internal routes require the service key and serve the MCP tools', async () => {
  expect((await request(app).get(`/internal/jobs/${jobId}`)).status).toBe(401);
  const job = await request(app).get(`/internal/jobs/${jobId}`).set(svc);
  expect(job.body.mustHaveSkills).toEqual(['Node.js']);
  const list = await request(app).get(`/internal/jobs/${jobId}/candidates`).set(svc);
  expect(list.body).toHaveLength(2);
  const profile = await request(app).get(`/internal/candidates/${candidateIds[0]}`).set(svc);
  expect(profile.body.parsed.years_exp).toBe(5);

  const saved = await request(app).post(`/internal/jobs/${jobId}/shortlist`).set(svc).send({
    entries: [
      { candidate_id: candidateIds[0], decision: 'approve', score: 88, rank: 1, reasoning: 'Strong Node' },
      { candidate_id: candidateIds[1], decision: 'reject', score: 20, rank: 2 },
    ],
  });
  expect(saved.body.shortlisted).toBe(1);
  const app0 = await Application.findOne({ candidate: candidateIds[0] });
  expect(app0.stage).toBe('shortlisted');
  expect(app0.score).toBe(88);

  const shortlist = await request(app).get(`/api/jobs/${jobId}/shortlist`).set(auth);
  expect(shortlist.body.applications[0].score).toBe(88);
});

test('LLM usage is recorded and summarised', async () => {
  for (const cost of [0.01, 0.03]) {
    const r = await request(app).post('/internal/llm-calls').set(svc).send({
      purpose: 'parse_resume', model: 'claude-opus-5-5', input_tokens: 1000, output_tokens: 500,
      latency_ms: 1200, cost_usd: cost, candidate_id: candidateIds[0], job_id: 'not-an-id',
    });
    expect(r.status).toBe(201);
  }
  expect(await LlmCall.countDocuments()).toBe(2);
  const stats = await request(app).get('/api/stats/llm').set(auth);
  expect(stats.body.costPerResumeUsd).toBeCloseTo(0.02);
  expect(stats.body.byPurpose[0].calls).toBe(2);
});

test('ask proxies the AI service SSE stream', async () => {
  const sse = 'event: sources\ndata: []\n\nevent: token\ndata: "Hello"\n\nevent: done\ndata: {}\n\n';
  global.fetch = jest.fn(async (url, opts) => {
    expect(String(url)).toMatch(/\/ask$/);
    expect(JSON.parse(opts.body).job_id).toBe(jobId);
    return new Response(sse, { headers: { 'Content-Type': 'text/event-stream' } });
  });
  const res = await request(app).post(`/api/jobs/${jobId}/ask`).set(auth).send({ question: 'Who knows Kafka?' });
  expect(res.status).toBe(200);
  expect(res.text).toContain('event: token');
});

test('screening routes proxy the agent and check job ownership', async () => {
  global.fetch = jest.fn(async (url) => {
    if (String(url).endsWith('/agent/screenings')) return json({ thread_id: 't1', status: 'running', job_id: jobId });
    if (String(url).endsWith('/agent/screenings/t1')) return json({ thread_id: 't1', status: 'awaiting_review', job_id: jobId, ranked: [] });
    if (String(url).endsWith('/agent/screenings/other')) return json({ thread_id: 'other', status: 'awaiting_review', job_id: 'someone-else' });
    if (String(url).endsWith('/resume')) return json({ thread_id: 't1', status: 'running', job_id: jobId });
    throw new Error(String(url));
  });
  expect((await request(app).post(`/api/jobs/${jobId}/screenings`).set(auth)).status).toBe(202);
  expect((await request(app).get(`/api/jobs/${jobId}/screenings/t1`).set(auth)).body.status).toBe('awaiting_review');
  expect((await request(app).get(`/api/jobs/${jobId}/screenings/other`).set(auth)).status).toBe(404);
  const bad = await request(app).post(`/api/jobs/${jobId}/screenings/t1/review`).set(auth).send({ decisions: { x: 'maybe' } });
  expect(bad.status).toBe(400);
  const ok = await request(app).post(`/api/jobs/${jobId}/screenings/t1/review`).set(auth).send({ decisions: { [candidateIds[0]]: 'approve' } });
  expect(ok.status).toBe(200);
});

test('AI service outage returns 503', async () => {
  global.fetch = jest.fn(async () => {
    throw new TypeError('fetch failed');
  });
  const res = await request(app).post(`/api/jobs/${jobId}/screenings`).set(auth);
  expect(res.status).toBe(503);
});
