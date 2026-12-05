import path from 'node:path';

export const config = {
  port: Number(process.env.PORT) || 4000,
  mongoUri: process.env.MONGO_URI || 'mongodb://localhost:27017/hireiq',
  jwtSecret: process.env.JWT_SECRET || 'dev-only-change-me',
  jwtExpiresIn: process.env.JWT_EXPIRES_IN || '7d',
  uploadDir: path.resolve(process.env.UPLOAD_DIR || 'uploads'),
  maxUploadMb: Number(process.env.MAX_UPLOAD_MB) || 5,
  redisUrl: process.env.REDIS_URL || 'redis://localhost:6379',
  queueDriver: process.env.QUEUE_DRIVER || 'bullmq',
  aiUrl: process.env.AI_URL || 'http://localhost:8000',
  serviceKey: process.env.SERVICE_KEY || 'dev-service-key',
  corsOrigin: process.env.CORS_ORIGIN || 'http://localhost:5173',
};

if (process.env.NODE_ENV === 'production') {
  if (config.jwtSecret === 'dev-only-change-me') throw new Error('JWT_SECRET must be set in production');
  if (config.serviceKey === 'dev-service-key') throw new Error('SERVICE_KEY must be set in production');
}
