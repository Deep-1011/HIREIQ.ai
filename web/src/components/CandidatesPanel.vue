<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { api, openResume } from '../lib/api.js';

const props = defineProps({ jobId: { type: String, required: true } });
const emit = defineEmits(['loaded']);
const candidates = ref([]);
const files = ref([]);
const dragging = ref(false);
const uploading = ref(false);
const message = ref('');
const error = ref('');
const selected = ref(null);
let timer = null;

const counts = computed(() =>
  candidates.value.reduce((acc, c) => ({ ...acc, [c.status]: (acc[c.status] || 0) + 1 }), {}),
);
const busy = computed(() => candidates.value.some((c) => c.status === 'uploaded' || c.status === 'parsing'));

async function load() {
  const res = await api(`/jobs/${props.jobId}/candidates`);
  candidates.value = res.candidates;
  emit('loaded', res.candidates);
  if (selected.value) selected.value = res.candidates.find((c) => c._id === selected.value._id) || null;
  schedule();
}

// Poll every 2s while any resume is still queued or parsing, so status updates live.
function schedule() {
  clearTimeout(timer);
  if (busy.value) timer = setTimeout(load, 2000);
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
    const { candidates: added } = await api(`/jobs/${props.jobId}/resumes`, { method: 'POST', form });
    message.value = `Uploaded ${added.length} resume${added.length === 1 ? '' : 's'}. Parsing in the background…`;
    files.value = [];
    await load();
  } catch (e) {
    error.value = e.message;
  } finally {
    uploading.value = false;
  }
}

async function reparse(c) {
  await api(`/candidates/${c._id}/reparse`, { method: 'POST' });
  await load();
}

const kb = (n) => `${Math.round(n / 1024)} KB`;

onMounted(load);
onBeforeUnmount(() => clearTimeout(timer));
</script>

<template>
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
    <div class="page-head">
      <h2>Candidates ({{ candidates.length }})</h2>
      <p class="muted small">
        <span v-for="(n, s) in counts" :key="s" class="badge" :class="s">{{ s }} {{ n }}</span>
        <span v-if="busy"> · updating live</span>
      </p>
    </div>
    <p v-if="!candidates.length" class="muted">No resumes uploaded yet.</p>
    <div v-else class="split">
      <table class="table">
        <thead><tr><th>Name</th><th>Status</th><th>Skills</th><th>Exp</th><th>Stage</th></tr></thead>
        <tbody>
          <tr v-for="c in candidates" :key="c._id" :class="{ active: selected?._id === c._id }" @click="selected = c">
            <td>
              <strong>{{ c.name }}</strong>
              <span v-if="c.guardrails?.injectionDetected" class="badge failed" title="Prompt injection text found and removed">⚠ injection</span>
              <div class="muted small">{{ c.parsed?.headline || c.resume.originalName }}</div>
            </td>
            <td><span class="badge" :class="c.status">{{ c.status }}</span></td>
            <td><span v-for="s in (c.parsed?.skills || []).slice(0, 5)" :key="s" class="chip">{{ s }}</span></td>
            <td>{{ c.parsed?.years_exp ?? '–' }}</td>
            <td>{{ c.stage }}<span v-if="c.score != null" class="muted"> · {{ c.score }}</span></td>
          </tr>
        </tbody>
      </table>

      <aside v-if="selected" class="card detail">
        <div class="page-head">
          <h3>{{ selected.name }}</h3>
          <button class="link" @click="selected = null">close</button>
        </div>
        <p class="muted">{{ selected.parsed?.headline }}</p>
        <p v-if="selected.error" class="error">{{ selected.error }}</p>
        <p v-if="selected.guardrails?.injectionDetected" class="error">
          Prompt-injection text was found in this resume and removed before AI processing:
          <em>{{ selected.guardrails.matches.join('; ') }}</em>
        </p>
        <template v-if="selected.parsed">
          <p><strong>{{ selected.parsed.years_exp ?? '?' }} years</strong> · {{ selected.parsed.email }}</p>
          <p><span v-for="s in selected.parsed.skills" :key="s" class="chip">{{ s }}</span></p>
          <h4>Experience</h4>
          <ul>
            <li v-for="(e, i) in selected.parsed.experience" :key="i">
              <strong>{{ e.title }}</strong> at {{ e.company }} <span class="muted">{{ e.start }} – {{ e.end }}</span>
              <div class="small">{{ e.summary }}</div>
            </li>
          </ul>
          <h4>Education</h4>
          <ul><li v-for="(e, i) in selected.parsed.education" :key="i">{{ e.degree }}<span v-if="e.institution">, {{ e.institution }}</span> {{ e.year }}</li></ul>
          <h4 v-if="selected.parsed.projects?.length">Projects</h4>
          <ul><li v-for="(p, i) in selected.parsed.projects" :key="i"><strong>{{ p.name }}</strong>: {{ p.summary }}</li></ul>
        </template>
        <p v-if="selected.scoreReasoning"><strong>Agent score {{ selected.score }}:</strong> {{ selected.scoreReasoning }}</p>
        <div class="row">
          <button @click="openResume(selected._id)">Open PDF</button>
          <button :disabled="selected.status === 'parsing'" @click="reparse(selected)">Re-parse</button>
        </div>
      </aside>
    </div>
  </section>
</template>
