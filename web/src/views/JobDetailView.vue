<script setup>
import { onMounted, ref } from 'vue';
import { api, openResume } from '../lib/api.js';

const props = defineProps({ id: { type: String, required: true } });
const job = ref(null);
const candidates = ref([]);
const files = ref([]);
const dragging = ref(false);
const uploading = ref(false);
const message = ref('');
const error = ref('');

async function load() {
  const [j, c] = await Promise.all([api(`/jobs/${props.id}`), api(`/jobs/${props.id}/candidates`)]);
  job.value = j.job;
  candidates.value = c.candidates;
}

function pick(list) {
  const all = Array.from(list);
  const pdfs = all.filter((f) => f.type === 'application/pdf' || /\.pdf$/i.test(f.name));
  error.value = pdfs.length < all.length ? 'Only PDF files are accepted; others were skipped.' : '';
  files.value = [...files.value, ...pdfs].slice(0, 20);
}

function onDrop(e) {
  dragging.value = false;
  pick(e.dataTransfer.files);
}

async function upload() {
  if (!files.value.length) return;
  uploading.value = true;
  error.value = '';
  message.value = '';
  const form = new FormData();
  files.value.forEach((f) => form.append('resumes', f));
  try {
    const { candidates: added } = await api(`/jobs/${props.id}/resumes`, { method: 'POST', form });
    message.value = `Uploaded ${added.length} resume${added.length === 1 ? '' : 's'}.`;
    files.value = [];
    await load();
  } catch (e) {
    error.value = e.message;
  } finally {
    uploading.value = false;
  }
}

const kb = (n) => `${Math.round(n / 1024)} KB`;

onMounted(load);
</script>

<template>
  <div v-if="job">
    <div class="page-head">
      <div>
        <h1>{{ job.title }}</h1>
        <p class="muted">{{ job.experience.min }}–{{ job.experience.max || '∞' }} yrs · {{ job.status }}</p>
      </div>
      <RouterLink :to="`/jobs/${id}/edit`" class="button">Edit job</RouterLink>
    </div>
    <p class="pre">{{ job.description }}</p>
    <p><span v-for="s in job.mustHaveSkills" :key="s" class="chip">{{ s }}</span></p>

    <section class="card">
      <h2>Upload resumes</h2>
      <label
        class="dropzone"
        :class="{ dragging }"
        @dragover.prevent="dragging = true"
        @dragleave="dragging = false"
        @drop.prevent="onDrop"
      >
        <input type="file" accept="application/pdf,.pdf" multiple hidden @change="pick($event.target.files); $event.target.value = ''" />
        Drag PDFs here or click to choose (up to 20, 5 MB each)
      </label>
      <ul v-if="files.length" class="files">
        <li v-for="(f, i) in files" :key="i">
          {{ f.name }} <small class="muted">{{ kb(f.size) }}</small>
          <button class="link danger" @click="files.splice(i, 1)">remove</button>
        </li>
      </ul>
      <p v-if="error" class="error">{{ error }}</p>
      <p v-if="message" class="success">{{ message }}</p>
      <button class="primary" :disabled="!files.length || uploading" @click="upload">
        {{ uploading ? 'Uploading…' : `Upload ${files.length || ''} resume${files.length === 1 ? '' : 's'}` }}
      </button>
    </section>

    <section>
      <h2>Candidates ({{ candidates.length }})</h2>
      <p v-if="!candidates.length" class="muted">No resumes uploaded yet.</p>
      <table v-else class="table">
        <thead><tr><th>Name</th><th>File</th><th>Status</th><th>Stage</th><th>Uploaded</th></tr></thead>
        <tbody>
          <tr v-for="c in candidates" :key="c._id">
            <td>{{ c.name }}</td>
            <td><button class="link" @click="openResume(c._id)">{{ c.resume.originalName }}</button></td>
            <td><span class="badge" :class="c.status">{{ c.status }}</span></td>
            <td>{{ c.stage }}</td>
            <td>{{ new Date(c.createdAt).toLocaleString() }}</td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>
