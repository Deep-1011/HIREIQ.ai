import { Router } from 'express';
import { LlmCall } from '../models/LlmCall.js';
import { Candidate } from '../models/Candidate.js';
import { requireAuth, requireRole } from '../middleware/auth.js';
import { asyncHandler } from '../middleware/errors.js';

const router = Router();
router.use(requireAuth, requireRole('admin', 'recruiter'));

// Token, cost and latency per LLM purpose, plus average cost per parsed resume.
router.get(
  '/llm',
  asyncHandler(async (req, res) => {
    const byPurpose = await LlmCall.aggregate([
      {
        $group: {
          _id: '$purpose',
          calls: { $sum: 1 },
          failures: { $sum: { $cond: ['$ok', 0, 1] } },
          inputTokens: { $sum: '$inputTokens' },
          outputTokens: { $sum: '$outputTokens' },
          costUsd: { $sum: '$costUsd' },
          avgLatencyMs: { $avg: '$latencyMs' },
          p95LatencyMs: { $percentile: { input: '$latencyMs', p: [0.95], method: 'approximate' } },
        },
      },
      { $sort: { _id: 1 } },
    ]);
    const statuses = await Candidate.aggregate([{ $group: { _id: '$status', n: { $sum: 1 } } }]);
    const parse = byPurpose.find((p) => p._id === 'parse_resume');
    res.json({
      byPurpose: byPurpose.map((p) => ({ ...p, purpose: p._id, p95LatencyMs: p.p95LatencyMs?.[0] ?? null })),
      totalCostUsd: byPurpose.reduce((s, p) => s + (p.costUsd || 0), 0),
      costPerResumeUsd: parse && parse.calls ? parse.costUsd / parse.calls : null,
      candidates: Object.fromEntries(statuses.map((s) => [s._id, s.n])),
      recent: await LlmCall.find().sort({ createdAt: -1 }).limit(20),
    });
  }),
);

export default router;
