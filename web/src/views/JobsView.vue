<script setup>
import { onMounted, ref } from 'vue';
import { api } from '../lib/api.js';

const jobs = ref([]);
const loading = ref(true);
const error = ref('');

async function load() {
  try {
    jobs.value = (await api('/jobs')).jobs;
  } catch (e) {
    error.value = e.message;
  } finally {
    loading.value = false;
  }
}

async function remove(job) {
  if (!window.confirm(`Delete "${job.title}" and its applications?`)) return;
  await api(`/jobs/${job._id}`, { method: 'DELETE' });
  jobs.value = jobs.value.filter((j) => j._id !== job._id);
}

onMounted(load);
</script>

<template>
  <div class="page-head">
    <h1>Jobs</h1>
    <RouterLink to="/jobs/new" class="button primary">Create job</RouterLink>
  </div>
  <p v-if="loading" class="muted">Loading…</p>
  <p v-else-if="error" class="error">{{ error }}</p>
  <p v-else-if="!jobs.length" class="muted">No jobs yet. Create your first one.</p>
  <table v-else class="table">
    <thead>
      <tr><th>Title</th><th>Must-have skills</th><th>Experience</th><th>Candidates</th><th>Status</th><th></th></tr>
    </thead>
    <tbody>
      <tr v-for="job in jobs" :key="job._id">
        <td><RouterLink :to="`/jobs/${job._id}`">{{ job.title }}</RouterLink></td>
        <td><span v-for="s in job.mustHaveSkills" :key="s" class="chip">{{ s }}</span></td>
        <td>{{ job.experience.min }}–{{ job.experience.max || '∞' }} yrs</td>
        <td>{{ job.candidateCount }}</td>
        <td><span class="badge">{{ job.status }}</span></td>
        <td class="actions">
          <RouterLink :to="`/jobs/${job._id}/edit`">Edit</RouterLink>
          <button class="link danger" @click="remove(job)">Delete</button>
        </td>
      </tr>
    </tbody>
  </table>
</template>
