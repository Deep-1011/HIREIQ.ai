import { rateLimit, ipKeyGenerator } from 'express-rate-limit';

const isTest = process.env.NODE_ENV === 'test';

// Brute-force protection on login/register.
export const authLimiter = rateLimit({
  windowMs: 15 * 60 * 1000,
  limit: isTest ? 1000 : 30,
  standardHeaders: 'draft-8',
  legacyHeaders: false,
  message: { error: 'Too many attempts, try again later' },
});

// LLM-backed routes cost money: cap them per user.
export const askLimiter = rateLimit({
  windowMs: 60 * 1000,
  limit: isTest ? 1000 : 20,
  keyGenerator: (req) => (req.user ? String(req.user._id) : ipKeyGenerator(req.ip)),
  standardHeaders: 'draft-8',
  legacyHeaders: false,
  message: { error: 'Too many AI requests, slow down a little' },
});
