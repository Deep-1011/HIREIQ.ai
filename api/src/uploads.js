import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import multer from 'multer';
import { config } from './config.js';
import { Candidate } from './models/Candidate.js';
import { Application } from './models/Application.js';
import { HttpError } from './middleware/errors.js';

fs.mkdirSync(config.uploadDir, { recursive: true });

const storage = multer.diskStorage({
  destination: config.uploadDir,
  filename: (req, file, cb) => cb(null, `${crypto.randomUUID()}.pdf`),
});

export const uploadResumes = multer({
  storage,
  limits: { fileSize: config.maxUploadMb * 1024 * 1024, files: 20 },
  fileFilter: (req, file, cb) => {
    const isPdf = file.mimetype === 'application/pdf' && /\.pdf$/i.test(file.originalname);
    cb(isPdf ? null : new HttpError(400, `${file.originalname} is not a PDF`), isPdf);
  },
}).array('resumes', 20);

// Check the PDF magic bytes, since the mimetype comes from the client.
function looksLikePdf(filePath) {
  const fd = fs.openSync(filePath, 'r');
  const buf = Buffer.alloc(5);
  fs.readSync(fd, buf, 0, 5, 0);
  fs.closeSync(fd);
  return buf.toString('latin1') === '%PDF-';
}

const nameFromFile = (original) =>
  path.basename(original, path.extname(original)).replace(/[_-]+/g, ' ').replace(/\s+/g, ' ').trim();

export async function createCandidatesForJob(job, files, user) {
  const bad = files.find((f) => !looksLikePdf(f.path));
  if (bad) {
    files.forEach((f) => fs.rmSync(f.path, { force: true }));
    throw new HttpError(400, `${bad.originalname} is not a valid PDF`);
  }
  const candidates = [];
  for (const f of files) {
    const candidate = await Candidate.create({
      name: nameFromFile(f.originalname),
      resume: { originalName: f.originalname, storedName: f.filename, mimeType: f.mimetype, size: f.size },
      uploadedBy: user._id,
    });
    await Application.create({ job: job._id, candidate: candidate._id });
    candidates.push(candidate);
  }
  return candidates;
}

export const resumePath = (candidate) => path.join(config.uploadDir, candidate.resume.storedName);
