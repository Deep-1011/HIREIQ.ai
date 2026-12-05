import mongoose from 'mongoose';

// One row per LLM call made by the AI service (parsing, scoring, /ask).
const llmCallSchema = new mongoose.Schema(
  {
    purpose: { type: String, required: true, index: true },
    model: String,
    inputTokens: Number,
    outputTokens: Number,
    costUsd: Number,
    latencyMs: Number,
    attempts: Number,
    ok: Boolean,
    candidate: { type: mongoose.Schema.Types.ObjectId, ref: 'Candidate' },
    job: { type: mongoose.Schema.Types.ObjectId, ref: 'Job' },
  },
  { timestamps: true },
);

export const LlmCall = mongoose.model('LlmCall', llmCallSchema);
