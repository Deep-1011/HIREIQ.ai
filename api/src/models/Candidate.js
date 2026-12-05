import mongoose from 'mongoose';

// Week 2 fills in `parsed` via the AI service; status drives the live UI.
export const CANDIDATE_STATUSES = ['uploaded', 'parsing', 'parsed', 'failed'];

const candidateSchema = new mongoose.Schema(
  {
    name: { type: String, trim: true },
    email: { type: String, lowercase: true, trim: true },
    resume: {
      originalName: { type: String, required: true },
      storedName: { type: String, required: true },
      mimeType: { type: String, required: true },
      size: { type: Number, required: true },
    },
    status: { type: String, enum: CANDIDATE_STATUSES, default: 'uploaded' },
    // Output of the AI service's /parse-resume (schema lives in ai/app/schemas.py).
    parsed: { type: mongoose.Schema.Types.Mixed, default: null },
    text: { type: String, select: false },
    pages: Number,
    guardrails: {
      injectionDetected: { type: Boolean, default: false },
      matches: [String],
    },
    indexedChunks: Number,
    parsedAt: Date,
    attempts: { type: Number, default: 0 },
    error: String,
    uploadedBy: { type: mongoose.Schema.Types.ObjectId, ref: 'User', required: true },
  },
  { timestamps: true },
);

export const Candidate = mongoose.model('Candidate', candidateSchema);
