<script setup>
import { nextTick, ref } from 'vue';
import { streamSSE } from '../lib/api.js';

const props = defineProps({ jobId: { type: String, required: true } });
const question = ref('');
const messages = ref([]);
const busy = ref(false);
const log = ref(null);
const examples = ['Who has Kafka and 3+ years of Node.js?', 'Which candidates have built RAG systems?', 'Who has worked with Kubernetes?'];

// Split "text [1] more [2]" into parts so citations render as clickable chips.
function parts(text) {
  return text.split(/(\[\d+\])/g).map((p) => {
    const m = /^\[(\d+)\]$/.exec(p);
    return m ? { cite: Number(m[1]) } : { text: p };
  });
}

async function ask(q = question.value) {
  if (!q.trim() || busy.value) return;
  question.value = '';
  messages.value.push({ role: 'user', text: q });
  const answer = { role: 'assistant', text: '', sources: [], open: null, usage: null, error: '' };
  messages.value.push(answer);
  const msg = messages.value[messages.value.length - 1];
  busy.value = true;
  try {
    await streamSSE(`/jobs/${props.jobId}/ask`, { question: q }, (event, data) => {
      if (event === 'sources') msg.sources = data;
      else if (event === 'token') msg.text += data;
      else if (event === 'usage') msg.usage = data;
      else if (event === 'error') msg.error = data.message;
      nextTick(() => log.value?.scrollTo({ top: log.value.scrollHeight }));
    });
  } catch (e) {
    msg.error = e.message;
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <section class="card chat">
    <h2>Ask about this candidate pool</h2>
    <p class="muted small">Hybrid search (BM25 + vectors) over parsed resumes, answered by Claude with citations.</p>
    <div ref="log" class="chat-log">
      <p v-if="!messages.length" class="muted">
        Try:
        <button v-for="e in examples" :key="e" class="chip as-button" @click="ask(e)">{{ e }}</button>
      </p>
      <div v-for="(m, i) in messages" :key="i" class="msg" :class="m.role">
        <template v-if="m.role === 'user'">{{ m.text }}</template>
        <template v-else>
          <p class="answer">
            <template v-for="(p, j) in parts(m.text)" :key="j">
              <button v-if="p.cite" class="cite" @click="m.open = m.open === p.cite ? null : p.cite">{{ p.cite }}</button>
              <span v-else>{{ p.text }}</span>
            </template>
            <span v-if="busy && i === messages.length - 1" class="cursor">▍</span>
          </p>
          <p v-if="m.error" class="error">{{ m.error }}</p>
          <blockquote v-if="m.open" class="source">
            <strong>[{{ m.open }}] {{ m.sources[m.open - 1]?.candidate_name }}</strong> · {{ m.sources[m.open - 1]?.section }}
            <pre>{{ m.sources[m.open - 1]?.text }}</pre>
          </blockquote>
          <details v-if="m.sources.length" class="small">
            <summary>{{ m.sources.length }} sources<span v-if="m.usage"> · {{ m.usage.input_tokens + m.usage.output_tokens }} tokens · ${{ m.usage.cost_usd.toFixed(4) }} · {{ (m.usage.latency_ms / 1000).toFixed(1) }}s</span></summary>
            <ol><li v-for="s in m.sources" :key="s.id">{{ s.candidate_name }} <span class="muted">({{ s.section }})</span></li></ol>
          </details>
        </template>
      </div>
    </div>
    <form class="row" @submit.prevent="ask()">
      <input v-model="question" placeholder="Who has Kafka and 3+ years of Node.js?" :disabled="busy" />
      <button class="primary" :disabled="busy || !question.trim()">Ask</button>
    </form>
  </section>
</template>
