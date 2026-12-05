import mongoose from 'mongoose';

export const STAGES = ['applied', 'screening', 'shortlisted', 'rejected'];

const applicationSchema = new mongoose.Schema(
  {
    job: { type: mongoose.Schema.Types.ObjectId, ref: 'Job', required: true, index: true },
    candidate: { type: mongoose.Schema.Types.ObjectId, ref: 'Candidate', required: true },
    stage: { type: String, enum: STAGES, default: 'applied' },
    score: { type: Number, min: 0, max: 100 },
    scoreReasoning: String,
    rank: Number,
    skillsMatched: [String],
    skillsMissing: [String],
    experienceFit: String,
    screenedAt: Date,
  },
  { timestamps: true },
);

applicationSchema.index({ job: 1, candidate: 1 }, { unique: true });

export const Application = mongoose.model('Application', applicationSchema);
