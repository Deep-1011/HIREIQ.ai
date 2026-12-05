<script setup>
import { onMounted, ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { api } from '../lib/api.js';
import CandidatesPanel from '../components/CandidatesPanel.vue';
import AskPanel from '../components/AskPanel.vue';
import ScreeningPanel from '../components/ScreeningPanel.vue';

const props = defineProps({ id: { type: String, required: true } });
const route = useRoute();
const router = useRouter();
const job = ref(null);
const tab = ref(route.query.tab || 'candidates');
const panelKey = ref(0);
const tabs = [
  ['candidates', 'Candidates'],
  ['ask', 'Ask (RAG)'],
  ['screen', 'Screen with AI'],
];

function go(name) {
  tab.value = name;
  router.replace({ query: { tab: name } });
}

onMounted(async () => {
  job.value = (await api(`/jobs/${props.id}`)).job;
});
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
    <details>
      <summary>Job description</summary>
      <p class="pre">{{ job.description }}</p>
    </details>
    <p><span v-for="s in job.mustHaveSkills" :key="s" class="chip">{{ s }}</span></p>

    <nav class="tabs">
      <button v-for="[name, label] in tabs" :key="name" :class="{ active: tab === name }" @click="go(name)">{{ label }}</button>
    </nav>
    <CandidatesPanel v-if="tab === 'candidates'" :key="panelKey" :job-id="id" />
    <AskPanel v-else-if="tab === 'ask'" :job-id="id" />
    <ScreeningPanel v-else :job-id="id" @saved="panelKey++" />
  </div>
</template>
