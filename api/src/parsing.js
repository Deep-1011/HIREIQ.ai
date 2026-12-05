// The work done for one queued resume: parse with the AI service, store the result, index for search.
import { Candidate } from './models/Candidate.js';
import { Application } from './models/Application.js';
import { resumePath } from './uploads.js';
import * as ai from './services/ai.js';

export async function processCandidate(candidateId, { attempt = 1, maxAttempts = 3 } = {}) {
  const candidate = await Candidate.findById(candidateId);
  if (!candidate) return { skipped: 'candidate deleted' };

  await Candidate.updateOne({ _id: candidate._id }, { status: 'parsing', attempts: attempt, error: null });
  try {
    const result = await ai.parseResume(candidate._id, resumePath(candidate), candidate.resume.originalName);
    const { parsed } = result;
    const name = parsed.name || candidate.name;
    const jobIds = (await Application.find({ candidate: candidate._id }).distinct('job')).map(String);
    const index = await ai.indexCandidate({
      candidate_id: String(candidate._id),
      name,
      job_ids: jobIds,
      parsed,
      text: result.text,
    });
    await Candidate.updateOne(
      { _id: candidate._id },
      {
        status: 'parsed',
        name,
        email: parsed.email || undefined,
        parsed,
        text: result.text,
        pages: result.pages,
        guardrails: {
          injectionDetected: result.guardrails.injection_detected,
          matches: result.guardrails.matches,
        },
        indexedChunks: index.chunks,
        parsedAt: new Date(),
        error: null,
      },
    );
    return { ok: true };
  } catch (err) {
    // Non-retryable errors (e.g. unreadable PDF) fail right away; others fail after the last attempt.
    const final = err.retryable === false || attempt >= maxAttempts || (err.status && err.status < 500);
    await Candidate.updateOne(
      { _id: candidate._id },
      { status: final ? 'failed' : 'uploaded', error: err.message },
    );
    if (final) return { failed: err.message };
    throw err;
  }
}
