// Service-to-service routes for the AI service and MCP server. Not exposed to browsers.
import { Router } from 'express';
import { z } from 'zod';
import { config } from '../config.js';
import { Job } from '../models/Job.js';
import { Candidate } from '../models/Candidate.js';
import { Application } from '../models/Application.js';
import { LlmCall } from '../models/LlmCall.js';
import { asyncHandler, HttpError } from '../middleware/errors.js';

const router = Router();

router.use((req, res, next) =>
  req.headers['x-service-key'] === config.serviceKey ? next() : res.status(401).json({ error: 'Invalid service key' }),
);

const jobView = (j) => ({
  id: String(j._id),
  title: j.title,
  description: j.description,
  mustHaveSkills: j.mustHaveSkills,
  experience: j.experience,
  status: j.status,
});

router.get(
  '/jobs/:id',
  asyncHandler(async (req, res) => {
    const job = await Job.findById(req.params.id);
    if (!job) throw new HttpError(404, 'Job not found');
    res.json(jobView(job));
  }),
);

router.get(
  '/jobs/:id/candidates',
  asyncHandler(async (req, res) => {
    const apps = await Application.find({ job: req.params.id }).populate('candidate', 'name status');
    res.json(apps.filter((a) => a.candidate).map((a) => ({ id: String(a.candidate._id), name: a.candidate.name, status: a.candidate.status })));
  }),
);

router.get(
  '/candidates/:id',
  asyncHandler(async (req, res) => {
    const c = await Candidate.findById(req.params.id);
    if (!c) throw new HttpError(404, 'Candidate not found');
    res.json({ id: String(c._id), name: c.name, status: c.status, parsed: c.parsed, guardrails: c.guardrails });
  }),
);

const shortlistBody = z.object({
  entries: z.array(
    z.object({
      candidate_id: z.string(),
      decision: z.enum(['approve', 'reject']),
      score: z.number().min(0).max(100),
      rank: z.number().nullish(),
      reasoning: z.string().default(''),
      skills_matched: z.array(z.string()).default([]),
      skills_missing: z.array(z.string()).default([]),
      experience_fit: z.string().default(''),
    }),
  ),
});

router.post(
  '/jobs/:id/shortlist',
  asyncHandler(async (req, res) => {
    const { entries } = shortlistBody.parse(req.body);
    const now = new Date();
    const result = await Application.bulkWrite(
      entries.map((e) => ({
        updateOne: {
          filter: { job: req.params.id, candidate: e.candidate_id },
          update: {
            stage: e.decision === 'approve' ? 'shortlisted' : 'rejected',
            score: e.score,
            rank: e.rank ?? undefined,
            scoreReasoning: e.reasoning,
            skillsMatched: e.skills_matched,
            skillsMissing: e.skills_missing,
            experienceFit: e.experience_fit,
            screenedAt: now,
          },
        },
      })),
    );
    res.json({ saved: result.modifiedCount, shortlisted: entries.filter((e) => e.decision === 'approve').length });
  }),
);

const llmCallBody = z.object({
  purpose: z.string(),
  model: z.string(),
  input_tokens: z.number(),
  output_tokens: z.number(),
  latency_ms: z.number(),
  cost_usd: z.number(),
  attempts: z.number().default(1),
  ok: z.boolean().default(true),
  candidate_id: z.string().nullish(),
  job_id: z.string().nullish(),
});

const objectIdOrNull = (v) => (v && /^[a-f0-9]{24}$/i.test(v) ? v : undefined);

router.post(
  '/llm-calls',
  asyncHandler(async (req, res) => {
    const c = llmCallBody.parse(req.body);
    await LlmCall.create({
      purpose: c.purpose,
      model: c.model,
      inputTokens: c.input_tokens,
      outputTokens: c.output_tokens,
      latencyMs: c.latency_ms,
      costUsd: c.cost_usd,
      attempts: c.attempts,
      ok: c.ok,
      candidate: objectIdOrNull(c.candidate_id),
      job: objectIdOrNull(c.job_id),
    });
    res.status(201).json({ ok: true });
  }),
);

export default router;
