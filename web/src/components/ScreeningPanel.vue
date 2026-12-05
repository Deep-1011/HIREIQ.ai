<script setup>
import { computed, onBeforeUnmount, ref } from 'vue';
import { api } from '../lib/api.js';

const props = defineProps({ jobId: { type: String, required: true } });
const emit = defineEmits(['saved']);
const screening = ref(null);
const decisions = ref({});
const error = ref('');
const shortlist = ref([]);
let timer = null;
const storageKey = computed(() => `hireiq.screening.${props.jobId}`);

const status = computed(() => screening.value?.status);
const approvedCount = computed(() => Object.values(decisions.value).filter((d) => d === 'approve').length);

async function poll() {
  clearTimeout(timer);
  try {
    screening.value = await api(`/jobs/${props.jobId}/screenings/${screening.value.thread_id}`);
  } catch (e) {
    error.value = e.message;
    localStorage.removeItem(storageKey.value);
    screening.value = null;
    return;
  }
  if (status.value === 'awaiting_review' && !Object.keys(decisions.value).length) {
    // Pre-select the agent's top 3 with a score of 60+; the recruiter makes the final call.
    decisions.value = Object.fromEntries(
      screening.value.ranked.map((r, i) => [r.candidate_id, i < 3 && r.score >= 60 ? 'approve' : 'reject']),
    );
  }
  if (status.value === 'running') timer = setTimeout(poll, 2000);
  if (status.value === 'completed') {
    localStorage.removeItem(storageKey.value);
    loadShortlist();
    emit('saved');
  }
}

async function start() {
  error.value = '';
  decisions.value = {};
  try {
    screening.value = await api(`/jobs/${props.jobId}/screenings`, { method: 'POST' });
    localStorage.setItem(storageKey.value, screening.value.thread_id);
    poll();
  } catch (e) {
    error.value = e.message;
  }
}

async function submit() {
  error.value = '';
  try {
    screening.value = await api(`/jobs/${props.jobId}/screenings/${screening.value.thread_id}/review`, {
      method: 'POST',
      body: { decisions: decisions.value },
    });
    poll();
  } catch (e) {
    error.value = e.message;
  }
}

async function loadShortlist() {
  shortlist.value = (await api(`/jobs/${props.jobId}/shortlist`)).applications;
}

// Resume a screening that was waiting for review when the page was closed (state is checkpointed).
const saved = localStorage.getItem(storageKey.value);
if (saved) {
  screening.value = { thread_id: saved, status: 'running' };
  poll();
}
loadShortlist();
onBeforeUnmount(() => clearTimeout(timer));
</script>

<template>
  <section class="card">
    <div class="page-head">
      <div>
        <h2>AI screening agent</h2>
        <p class="muted small">
          LangGraph agent: load job → retrieve candidates (MCP) → score each with Claude → rank → <strong>your review</strong> → save shortlist.
          Names and protected attributes are hidden from the scorer.
        </p>
      </div>
      <button class="primary" :disabled="status === 'running'" @click="start">
        {{ status === 'running' ? 'Screening…' : 'Screen candidates' }}
      </button>
    </div>
    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="status === 'running'" class="muted">
      Working on step <strong>{{ screening.step || 'starting' }}</strong>
      <span v-if="screening.candidates_considered"> · {{ screening.candidates_considered }} candidates</span>…
    </p>
    <p v-if="status === 'failed'" class="error">Screening failed: {{ screening.error }}</p>

    <template v-if="status === 'awaiting_review'">
      <p v-if="!screening.ranked.length" class="muted">No parsed candidates to screen yet.</p>
      <table v-else class="table">
        <thead><tr><th>#</th><th>Candidate</th><th>Score</th><th>Why</th><th>Decision</th></tr></thead>
        <tbody>
          <tr v-for="r in screening.ranked" :key="r.candidate_id">
            <td>{{ r.rank }}</td>
            <td><strong>{{ r.name }}</strong></td>
            <td><span class="score" :style="{ '--s': r.score }">{{ r.score }}</span></td>
            <td class="small">
              {{ r.explanation }}
              <div>
                <span v-for="s in r.skills_matched" :key="s" class="chip ok">✓ {{ s }}</span>
                <span v-for="s in r.skills_missing" :key="s" class="chip miss">✗ {{ s }}</span>
              </div>
              <div class="muted">Experience: {{ r.experience_fit }}</div>
            </td>
            <td class="decide">
              <button :class="{ primary: decisions[r.candidate_id] === 'approve' }" @click="decisions[r.candidate_id] = 'approve'">Approve</button>
              <button :class="{ danger: decisions[r.candidate_id] === 'reject' }" @click="decisions[r.candidate_id] = 'reject'">Reject</button>
            </td>
          </tr>
        </tbody>
      </table>
      <div class="row">
        <button class="primary" @click="submit">Save shortlist ({{ approvedCount }} approved)</button>
      </div>
    </template>
  </section>

  <section v-if="shortlist.length">
    <h2>Saved screening results</h2>
    <table class="table">
      <thead><tr><th>Rank</th><th>Candidate</th><th>Score</th><th>Stage</th><th>Reasoning</th></tr></thead>
      <tbody>
        <tr v-for="a in shortlist" :key="a._id">
          <td>{{ a.rank }}</td>
          <td>{{ a.candidate?.name }}</td>
          <td>{{ a.score }}</td>
          <td><span class="badge" :class="a.stage">{{ a.stage }}</span></td>
          <td class="small">{{ a.scoreReasoning }}</td>
        </tr>
      </tbody>
    </table>
  </section>
</template>
