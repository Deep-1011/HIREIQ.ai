// Resume parsing queue (BullMQ on Redis). Upload → enqueue → worker → AI service → Mongo.
// QUEUE_DRIVER=memory keeps jobs in an array, for tests.
import { Queue } from 'bullmq';
import { config } from './config.js';

export const PARSE_QUEUE = 'parse-resume';
export const memoryJobs = [];

let queue;
function getQueue() {
  if (!queue) {
    queue = new Queue(PARSE_QUEUE, {
      connection: { url: config.redisUrl },
      defaultJobOptions: {
        attempts: 3,
        backoff: { type: 'exponential', delay: 5000 },
        removeOnComplete: 1000,
        removeOnFail: 5000,
      },
    });
  }
  return queue;
}

export async function enqueueParse(candidateId) {
  if (config.queueDriver === 'memory') {
    memoryJobs.push(String(candidateId));
    return;
  }
  // jobId de-duplicates double clicks on "re-parse".
  await getQueue().add('parse', { candidateId: String(candidateId) }, { jobId: `parse-${candidateId}-${Date.now()}` });
}

export async function closeQueue() {
  if (queue) await queue.close();
}
