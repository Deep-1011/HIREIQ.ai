<script setup>
import { onMounted, ref } from 'vue';
import { api } from '../lib/api.js';

const stats = ref(null);
const usd = (n) => (n == null ? '–' : `$${n.toFixed(4)}`);
onMounted(async () => {
  stats.value = await api('/stats/llm');
});
</script>

<template>
  <h1>LLM usage</h1>
  <p class="muted">Every Claude call is logged with tokens, cost and latency.</p>
  <div v-if="stats">
    <div class="tiles">
      <div class="card tile"><div class="muted small">Total spend</div><div class="big">{{ usd(stats.totalCostUsd) }}</div></div>
      <div class="card tile"><div class="muted small">Cost per resume</div><div class="big">{{ usd(stats.costPerResumeUsd) }}</div></div>
      <div class="card tile"><div class="muted small">Resumes parsed</div><div class="big">{{ stats.candidates.parsed || 0 }}</div></div>
      <div class="card tile"><div class="muted small">Failed</div><div class="big">{{ stats.candidates.failed || 0 }}</div></div>
    </div>
    <table class="table">
      <thead><tr><th>Purpose</th><th>Calls</th><th>Failures</th><th>Input tokens</th><th>Output tokens</th><th>Cost</th><th>Avg latency</th><th>p95 latency</th></tr></thead>
      <tbody>
        <tr v-for="p in stats.byPurpose" :key="p.purpose">
          <td>{{ p.purpose }}</td><td>{{ p.calls }}</td><td>{{ p.failures }}</td>
          <td>{{ p.inputTokens.toLocaleString() }}</td><td>{{ p.outputTokens.toLocaleString() }}</td>
          <td>{{ usd(p.costUsd) }}</td><td>{{ (p.avgLatencyMs / 1000).toFixed(1) }}s</td>
          <td>{{ p.p95LatencyMs ? (p.p95LatencyMs / 1000).toFixed(1) + 's' : '–' }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
