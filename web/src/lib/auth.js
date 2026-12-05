import { reactive } from 'vue';

const saved = JSON.parse(localStorage.getItem('hireiq.auth') || 'null');

export const auth = reactive({
  token: saved?.token || null,
  user: saved?.user || null,
});

export function setSession(token, user) {
  auth.token = token;
  auth.user = user;
  localStorage.setItem('hireiq.auth', JSON.stringify({ token, user }));
}

export function clearSession() {
  auth.token = null;
  auth.user = null;
  localStorage.removeItem('hireiq.auth');
}
