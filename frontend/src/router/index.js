import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  {
    path: '/',
    name: 'Chat',
    component: () => import('../views/ChatView.vue'),
  },
  {
    path: '/admin/knowledge',
    name: 'Knowledge',
    component: () => import('../views/admin/KnowledgeView.vue'),
  },
  {
    path: '/admin/metrics',
    name: 'Metrics',
    component: () => import('../views/admin/MetricsView.vue'),
  },
  {
    path: '/admin/prompts',
    name: 'Prompts',
    component: () => import('../views/admin/PromptView.vue'),
  },
  {
    path: '/admin/history',
    name: 'History',
    component: () => import('../views/admin/HistoryView.vue'),
  },
  {
    path: '/admin/config',
    name: 'Config',
    component: () => import('../views/admin/ConfigView.vue'),
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

export default router
