<script setup>
import { useRouter } from 'vue-router';
import { auth, clearSession } from './lib/auth.js';

const router = useRouter();
function logout() {
  clearSession();
  router.push({ name: 'login' });
}
</script>

<template>
  <header v-if="auth.user" class="topbar">
    <RouterLink to="/jobs" class="brand">HireIQ</RouterLink>
    <nav>
      <RouterLink to="/jobs">Jobs</RouterLink>
      <RouterLink to="/jobs/new">Create job</RouterLink>
      <RouterLink to="/usage">LLM usage</RouterLink>
    </nav>
    <div class="me">
      <span>{{ auth.user.name }} <small class="badge">{{ auth.user.role }}</small></span>
      <button class="link" @click="logout">Log out</button>
    </div>
  </header>
  <main class="container">
    <RouterView />
  </main>
</template>
