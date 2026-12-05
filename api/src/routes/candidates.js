import { Router } from 'express';
import { Candidate } from '../models/Candidate.js';
import { Application } from '../models/Application.js';
import { Job } from '../models/Job.js';
import { requireAuth } from '../middleware/auth.js';
import { asyncHandler, HttpError } from '../middleware/errors.js';
import { resumePath } from '../uploads.js';
import { enqueueParse } from '../queue.js';

const router = Router();
router.use(requireAuth);

async function findVisibleCandidate(req) {
  const candidate = await Candidate.findById(req.params.id);
  if (!candidate) throw new HttpError(404, 'Candidate not found');
  if (req.user.role !== 'admin') {
    const jobIds = await Application.find({ candidate: candidate._id }).distinct('job');
    if (!(await Job.exists({ _id: { $in: jobIds }, createdBy: req.user._id }))) {
      throw new HttpError(404, 'Candidate not found');
    }
  }
  return candidate;
}

router.get(
  '/:id',
  asyncHandler(async (req, res) => {
    res.json({ candidate: await findVisibleCandidate(req) });
  }),
);

router.post(
  '/:id/reparse',
  asyncHandler(async (req, res) => {
    const candidate = await findVisibleCandidate(req);
    if (candidate.status === 'parsing') throw new HttpError(409, 'Already parsing');
    await Candidate.updateOne({ _id: candidate._id }, { status: 'uploaded', error: null });
    await enqueueParse(candidate._id);
    res.status(202).json({ ok: true });
  }),
);

router.get(
  '/:id/resume',
  asyncHandler(async (req, res) => {
    const candidate = await findVisibleCandidate(req);
    res.type('application/pdf');
    res.setHeader('Content-Disposition', `inline; filename="${encodeURIComponent(candidate.resume.originalName)}"`);
    res.sendFile(resumePath(candidate));
  }),
);

export default router;
