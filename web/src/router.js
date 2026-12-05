import { createRouter, createWebHistory } from 'vue-router';
import { auth } from './lib/auth.js';
import LoginView from './views/LoginView.vue';
import JobsView from './views/JobsView.vue';
import JobFormView from './views/JobFormView.vue';
import JobDetailView from './views/JobDetailView.vue';
import UsageView from './views/UsageView.vue';

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: LoginView, meta: { public: true } },
    { path: '/', redirect: '/jobs' },
    { path: '/jobs', name: 'jobs', component: JobsView },
    { path: '/jobs/new', name: 'job-new', component: JobFormView },
    { path: '/jobs/:id/edit', name: 'job-edit', component: JobFormView, props: true },
    { path: '/jobs/:id', name: 'job', component: JobDetailView, props: true },
    { path: '/usage', name: 'usage', component: UsageView },
  ],
});

router.beforeEach((to) => {
  if (!to.meta.public && !auth.token) return { name: 'login', query: { next: to.fullPath } };
  if (to.name === 'login' && auth.token) return { name: 'jobs' };
  return true;
});
