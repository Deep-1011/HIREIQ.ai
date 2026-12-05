import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import mongoose from 'mongoose';
import request from 'supertest';
import { MongoMemoryServer } from 'mongodb-memory-server';

process.env.NODE_ENV = 'test';
process.env.QUEUE_DRIVER = 'memory';
process.env.UPLOAD_DIR = fs.mkdtempSync(path.join(os.tmpdir(), 'hireiq-uploads-'));

const { createApp } = await import('../src/app.js');
const { User } = await import('../src/models/User.js');
const { memoryJobs } = await import('../src/queue.js');

const pdf = (text) => Buffer.from(`%PDF-1.4\n% ${text}\n%%EOF\n`);

let mongo;
let app;

beforeAll(async () => {
  mongo = await MongoMemoryServer.create();
  await mongoose.connect(mongo.getUri());
  app = createApp();
});

afterAll(async () => {
  await mongoose.disconnect();
  await mongo.stop();
  fs.rmSync(process.env.UPLOAD_DIR, { recursive: true, force: true });
});

async function register(email) {
  const res = await request(app)
    .post('/api/auth/register')
    .send({ name: 'Test', email, password: 'password123' });
  expect(res.status).toBe(201);
  return res.body.token;
}

const job = {
  title: 'Senior Node Engineer',
  description: 'Build APIs',
  mustHaveSkills: ['Node.js', 'MongoDB'],
  experience: { min: 3, max: 6 },
};

test('login → create job → upload 5 resumes', async () => {
  await register('flow@example.com');
  const login = await request(app)
    .post('/api/auth/login')
    .send({ email: 'flow@example.com', password: 'password123' });
  expect(login.status).toBe(200);
  expect(login.body.user.role).toBe('recruiter');
  const auth = { Authorization: `Bearer ${login.body.token}` };

  const created = await request(app).post('/api/jobs').set(auth).send(job);
  expect(created.status).toBe(201);
  const jobId = created.body.job._id;

  let req = request(app).post(`/api/jobs/${jobId}/resumes`).set(auth);
  for (let i = 1; i <= 5; i += 1) {
    req = req.attach('resumes', pdf(`resume ${i}`), { filename: `candidate_${i}.pdf`, contentType: 'application/pdf' });
  }
  const upload = await req;
  expect(upload.status).toBe(201);
  expect(upload.body.candidates).toHaveLength(5);
  expect(upload.body.candidates[0].status).toBe('uploaded');
  expect(memoryJobs).toEqual(expect.arrayContaining(upload.body.candidates.map((c) => c._id)));

  const list = await request(app).get(`/api/jobs/${jobId}/candidates`).set(auth);
  expect(list.body.candidates).toHaveLength(5);

  const jobs = await request(app).get('/api/jobs').set(auth);
  expect(jobs.body.jobs[0].candidateCount).toBe(5);

  const file = await request(app).get(`/api/candidates/${list.body.candidates[0]._id}/resume`).set(auth);
  expect(file.status).toBe(200);
  expect(file.headers['content-type']).toMatch(/pdf/);
});

test('rejects bad credentials, missing tokens and invalid jobs', async () => {
  await register('bad@example.com');
  const wrong = await request(app).post('/api/auth/login').send({ email: 'bad@example.com', password: 'nope' });
  expect(wrong.status).toBe(401);
  expect((await request(app).get('/api/jobs')).status).toBe(401);

  const token = await register('val@example.com');
  const res = await request(app)
    .post('/api/jobs')
    .set({ Authorization: `Bearer ${token}` })
    .send({ ...job, title: '', experience: { min: 5, max: 2 } });
  expect(res.status).toBe(400);
});

test('rejects non-PDF uploads', async () => {
  const token = await register('upload@example.com');
  const auth = { Authorization: `Bearer ${token}` };
  const { body } = await request(app).post('/api/jobs').set(auth).send(job);
  const txt = await request(app)
    .post(`/api/jobs/${body.job._id}/resumes`).set(auth)
    .attach('resumes', Buffer.from('hello'), { filename: 'cv.txt', contentType: 'text/plain' });
  expect(txt.status).toBe(400);
  const fake = await request(app)
    .post(`/api/jobs/${body.job._id}/resumes`).set(auth)
    .attach('resumes', Buffer.from('not a pdf'), { filename: 'cv.pdf', contentType: 'application/pdf' });
  expect(fake.status).toBe(400);
});

test('recruiters cannot see each other\'s jobs; admins can', async () => {
  const a = { Authorization: `Bearer ${await register('a@example.com')}` };
  const b = { Authorization: `Bearer ${await register('b@example.com')}` };
  const { body } = await request(app).post('/api/jobs').set(a).send(job);
  expect((await request(app).get(`/api/jobs/${body.job._id}`).set(b)).status).toBe(404);
  expect((await request(app).delete(`/api/jobs/${body.job._id}`).set(b)).status).toBe(404);

  await User.create({ name: 'Root', email: 'root@example.com', role: 'admin', passwordHash: await User.hashPassword('password123') });
  const admin = await request(app).post('/api/auth/login').send({ email: 'root@example.com', password: 'password123' });
  const res = await request(app).get(`/api/jobs/${body.job._id}`).set({ Authorization: `Bearer ${admin.body.token}` });
  expect(res.status).toBe(200);
});

test('updates and deletes a job', async () => {
  const auth = { Authorization: `Bearer ${await register('crud@example.com')}` };
  const { body } = await request(app).post('/api/jobs').set(auth).send(job);
  const upd = await request(app).put(`/api/jobs/${body.job._id}`).set(auth).send({ ...job, title: 'Lead Node Engineer' });
  expect(upd.body.job.title).toBe('Lead Node Engineer');
  expect((await request(app).delete(`/api/jobs/${body.job._id}`).set(auth)).status).toBe(204);
  expect((await request(app).get(`/api/jobs/${body.job._id}`).set(auth)).status).toBe(404);
});
