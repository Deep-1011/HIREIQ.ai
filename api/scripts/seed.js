// Creates a demo admin and recruiter so you can log in right away.
import mongoose from 'mongoose';
import { config } from '../src/config.js';
import { User } from '../src/models/User.js';

const users = [
  { name: 'Admin', email: 'admin@hireiq.dev', password: 'admin1234', role: 'admin' },
  { name: 'Demo Recruiter', email: 'recruiter@hireiq.dev', password: 'recruiter1234', role: 'recruiter' },
];

await mongoose.connect(config.mongoUri);
for (const u of users) {
  const passwordHash = await User.hashPassword(u.password);
  await User.findOneAndUpdate(
    { email: u.email },
    { name: u.name, email: u.email, role: u.role, passwordHash },
    { upsert: true },
  );
  console.log(`Seeded ${u.role}: ${u.email} / ${u.password}`);
}
await mongoose.disconnect();
