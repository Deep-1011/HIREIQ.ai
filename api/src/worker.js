// BullMQ worker: `npm run worker`. Runs separately from the API so parsing never blocks requests.
import mongoose from 'mongoose';
import { Worker } from 'bullmq';
import { config } from './config.js';
import { PARSE_QUEUE } from './queue.js';
import { processCandidate } from './parsing.js';

await mongoose.connect(config.mongoUri);
const concurrency = Number(process.env.WORKER_CONCURRENCY) || 3;

const worker = new Worker(
  PARSE_QUEUE,
  async (job) => {
    const result = await processCandidate(job.data.candidateId, {
      attempt: job.attemptsMade + 1,
      maxAttempts: job.opts.attempts || 1,
    });
    console.log(`[worker] ${job.data.candidateId}`, result);
    return result;
  },
  { connection: { url: config.redisUrl }, concurrency },
);

worker.on('failed', (job, err) => console.warn(`[worker] ${job?.data?.candidateId} attempt failed: ${err.message}`));
console.log(`[worker] listening on "${PARSE_QUEUE}" (concurrency ${concurrency})`);

const shutdown = async () => {
  await worker.close();
  await mongoose.disconnect();
  process.exit(0);
};
process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);
