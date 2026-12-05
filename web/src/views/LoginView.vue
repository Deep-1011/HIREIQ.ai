<script setup>
import { ref } from 'vue';
import { useRoute, useRouter } from 'vue-router';
import { api } from '../lib/api.js';
import { setSession } from '../lib/auth.js';

const route = useRoute();
const router = useRouter();
const mode = ref('login');
const form = ref({ name: '', email: '', password: '' });
const error = ref('');
const busy = ref(false);

async function submit() {
  error.value = '';
  busy.value = true;
  try {
    const path = mode.value === 'login' ? '/auth/login' : '/auth/register';
    const { token, user } = await api(path, { method: 'POST', body: form.value });
    setSession(token, user);
    router.push(route.query.next || '/jobs');
  } catch (e) {
    error.value = e.message;
  } finally {
    busy.value = false;
  }
}
</script>

<template>
  <div class="auth-card card">
    <h1>HireIQ</h1>
    <p class="muted">AI hiring assistant</p>
    <form @submit.prevent="submit">
      <label v-if="mode === 'register'">Name <input v-model="form.name" required /></label>
      <label>Email <input v-model="form.email" type="email" required autocomplete="email" /></label>
      <label>
        Password
        <input v-model="form.password" type="password" required :minlength="mode === 'register' ? 8 : 1" autocomplete="current-password" />
      </label>
      <p v-if="error" class="error">{{ error }}</p>
      <button class="primary" :disabled="busy">{{ mode === 'login' ? 'Log in' : 'Create account' }}</button>
    </form>
    <button class="link" @click="mode = mode === 'login' ? 'register' : 'login'">
      {{ mode === 'login' ? 'New recruiter? Create an account' : 'Have an account? Log in' }}
    </button>
  </div>
</template>
