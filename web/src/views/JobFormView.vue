<script setup>
import { onMounted, ref } from 'vue';
import { useRouter } from 'vue-router';
import { api } from '../lib/api.js';

const props = defineProps({ id: { type: String, default: null } });
const router = useRouter();
const form = ref({ title: '', description: '', skills: '', min: 0, max: 0, status: 'open' });
const error = ref('');
const busy = ref(false);

onMounted(async () => {
  if (!props.id) return;
  const { job } = await api(`/jobs/${props.id}`);
  form.value = {
    title: job.title,
    description: job.description,
    skills: job.mustHaveSkills.join(', '),
    min: job.experience.min,
    max: job.experience.max,
    status: job.status,
  };
});

async function submit() {
  error.value = '';
  busy.value = true;
  const f = form.value;
  const body = {
    title: f.title,
    description: f.description,
    mustHaveSkills: f.skills.split(',').map((s) => s.trim()).filter(Boolean),
    experience: { min: Number(f.min) || 0, max: Number(f.max) || 0 },
    status: f.status,
  };
  try {
    const { job } = props.id
      ? await api(`/jobs/${props.id}`, { method: 'PUT', body })
      : await api('/jobs', { method: 'POST', body });
    router.push(`/jobs/${job._id}`);
  } catch (e) {
    error.value = e.message;
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <h1>{{ id ? 'Edit job' : 'Create job' }}</h1>
  <form class="card form" @submit.prevent="submit">
    <label>Title <input v-model="form.title" required placeholder="Senior Node.js Engineer" /></label>
    <label>Description <textarea v-model="form.description" rows="6" required /></label>
    <label>
      Must-have skills <small class="muted">(comma separated)</small>
      <input v-model="form.skills" placeholder="Node.js, MongoDB, Kafka" />
    </label>
    <div class="row">
      <label>Min experience (yrs) <input v-model="form.min" type="number" min="0" /></label>
      <label>Max experience (yrs) <input v-model="form.max" type="number" min="0" /> <small class="muted">0 = no max</small></label>
      <label>
        Status
        <select v-model="form.status"><option>open</option><option>closed</option></select>
      </label>
    </div>
    <p v-if="error" class="error">{{ error }}</p>
    <div class="row">
      <button class="primary" :disabled="busy">{{ id ? 'Save' : 'Create job' }}</button>
      <RouterLink to="/jobs" class="button">Cancel</RouterLink>
    </div>
  </form>
</template>
