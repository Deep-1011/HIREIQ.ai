import { Router } from 'express';
import { z } from 'zod';
import { Job } from '../models/Job.js';
import { Application } from '../models/Application.js';
import { requireAuth } from '../middleware/auth.js';
import { asyncHandler, HttpError } from '../middleware/errors.js';
import { Readable } from 'node:stream';
import { uploadResumes, createCandidatesForJob } from '../uploads.js';
import { enqueueParse } from '../queue.js';
import { askLimiter } from '../middleware/rateLimit.js';
import * as ai from '../services/ai.js';

const router = Router();
router.use(requireAuth);

const jobBody = z
  .object({
    title: z.string().trim().min(1).max(200),
    description: z.string().trim().min(1),
    mustHaveSkills: z.array(z.string().trim().min(1)).default([]),
    experience: z
      .object({ min: z.number().min(0).default(0), max: z.number().min(0).default(0) })
      .default({ min: 0, max: 0 }),
    status: z.enum(['open', 'closed']).optional(),
  })
  .refine((j) => j.experience.max === 0 || j.experience.max >= j.experience.min, {
    message: 'experience.max must be >= experience.min',
    path: ['experience'],
  });

// Recruiters see and edit their own jobs; admins see everything.
const scope = (user) => (user.role === 'admin' ? {} : { createdBy: user._id });

async function findOwnedJob(req) {
  const job = await Job.findOne({ _id: req.params.id, ...scope(req.user) });
  if (!job) throw new HttpError(404, 'Job not found');
  return job;
}

router.get(
  '/',
  asyncHandler(async (req, res) => {
    const jobs = await Job.find(scope(req.user)).sort({ createdAt: -1 }).lean();
    const counts = await Application.aggregate([
      { $match: { job: { $in: jobs.map((j) => j._id) } } },
      { $group: { _id: '$job', n: { $sum: 1 } } },
    ]);
    const byJob = Object.fromEntries(counts.map((c) => [String(c._id), c.n]));
    res.json({ jobs: jobs.map((j) => ({ ...j, candidateCount: byJob[String(j._id)] || 0 })) });
  }),
);

router.post(
  '/',
  asyncHandler(async (req, res) => {
    const data = jobBody.parse(req.body);
    const job = await Job.create({ ...data, createdBy: req.user._id });
    res.status(201).json({ job });
  }),
);

router.get(
  '/:id',
  asyncHandler(async (req, res) => {
    res.json({ job: await findOwnedJob(req) });
  }),
);

router.put(
  '/:id',
  asyncHandler(async (req, res) => {
    const job = await findOwnedJob(req);
    job.set(jobBody.parse(req.body));
    await job.save();
    res.json({ job });
  }),
);

router.delete(
  '/:id',
  asyncHandler(async (req, res) => {
    const job = await findOwnedJob(req);
    const candidateIds = await Application.find({ job: job._id }).distinct('candidate');
    await Application.deleteMany({ job: job._id });
    await job.deleteOne();
    candidateIds.forEach((id) => ai.deleteCandidateIndex(id));
    res.status(204).end();
  }),
);

router.post(
  '/:id/resumes',
  asyncHandler(async (req, res, next) => {
    req.job = await findOwnedJob(req);
    next();
  }),
  uploadResumes,
  asyncHandler(async (req, res) => {
    if (!req.files?.length) throw new HttpError(400, 'Attach at least one PDF in the "resumes" field');
    const candidates = await createCandidatesForJob(req.job, req.files, req.user);
    await Promise.all(candidates.map((c) => enqueueParse(c._id)));
    res.status(201).json({ candidates });
  }),
);

router.get(
  '/:id/candidates',
  asyncHandler(async (req, res) => {
    const job = await findOwnedJob(req);
    const apps = await Application.find({ job: job._id }).populate('candidate').sort({ createdAt: -1 });
    res.json({
      candidates: apps
        .filter((a) => a.candidate)
        .map((a) => ({
          ...a.candidate.toObject(),
          applicationId: a._id,
          stage: a.stage,
          score: a.score,
          rank: a.rank,
          scoreReasoning: a.scoreReasoning,
        })),
    });
  }),
);

// RAG chat over this job's candidates. Streams Server-Sent Events from the AI service.
router.post(
  '/:id/ask',
  askLimiter,
  asyncHandler(async (req, res) => {
    const job = await findOwnedJob(req);
    const { question } = z.object({ question: z.string().trim().min(3).max(1000) }).parse(req.body);
    const upstream = await ai.askStream(job._id, question);
    res.writeHead(200, {
      'Content-Type': 'text/event-stream',
      'Cache-Control': 'no-cache, no-transform',
      Connection: 'keep-alive',
      'X-Accel-Buffering': 'no',
    });
    const stream = Readable.fromWeb(upstream.body);
    req.on('close', () => stream.destroy());
    stream.pipe(res);
  }),
);

// LangGraph screening agent: start a run, poll it, then approve/reject to resume it.
router.post(
  '/:id/screenings',
  askLimiter,
  asyncHandler(async (req, res) => {
    const job = await findOwnedJob(req);
    res.status(202).json(await ai.startScreening(job._id));
  }),
);

async function findScreening(req) {
  const job = await findOwnedJob(req);
  const screening = await ai.getScreening(req.params.threadId);
  if (screening.job_id && screening.job_id !== String(job._id)) throw new HttpError(404, 'Screening not found');
  return screening;
}

router.get(
  '/:id/screenings/:threadId',
  asyncHandler(async (req, res) => {
    res.json(await findScreening(req));
  }),
);

router.post(
  '/:id/screenings/:threadId/review',
  asyncHandler(async (req, res) => {
    await findScreening(req);
    const { decisions } = z
      .object({ decisions: z.record(z.string(), z.enum(['approve', 'reject'])) })
      .parse(req.body);
    res.json(await ai.resumeScreening(req.params.threadId, decisions));
  }),
);

router.get(
  '/:id/shortlist',
  asyncHandler(async (req, res) => {
    const job = await findOwnedJob(req);
    const apps = await Application.find({ job: job._id, screenedAt: { $ne: null } })
      .populate('candidate', 'name status parsed.headline parsed.years_exp')
      .sort({ score: -1 });
    res.json({ applications: apps });
  }),
);

export default router;
