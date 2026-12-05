import { Router } from 'express';
import { z } from 'zod';
import { Job } from '../models/Job.js';
import { Application } from '../models/Application.js';
import { requireAuth } from '../middleware/auth.js';
import { asyncHandler, HttpError } from '../middleware/errors.js';
import { uploadResumes, createCandidatesForJob } from '../uploads.js';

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
    await Application.deleteMany({ job: job._id });
    await job.deleteOne();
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
    res.status(201).json({ candidates });
  }),
);

router.get(
  '/:id/candidates',
  asyncHandler(async (req, res) => {
    const job = await findOwnedJob(req);
    const apps = await Application.find({ job: job._id }).populate('candidate').sort({ createdAt: -1 });
    res.json({
      candidates: apps.map((a) => ({ ...a.candidate.toObject(), applicationId: a._id, stage: a.stage })),
    });
  }),
);

export default router;
