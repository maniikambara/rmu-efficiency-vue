import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', redirect: '/dashboard' },
  { path: '/dashboard', name: 'Dashboard', component: () => import('@/views/Dashboard.vue'), meta: { title: 'Dashboard' } },
  { path: '/efficiency', name: 'Efficiency', component: () => import('@/views/Efficiency.vue'), meta: { title: 'Efisiensi DEA' } },
  { path: '/factors', name: 'Factors', component: () => import('@/views/Factors.vue'), meta: { title: 'Faktor Berpengaruh' } },
  { path: '/recommendation', name: 'Recommendation', component: () => import('@/views/Recommendation.vue'), meta: { title: 'Rekomendasi GA' } },
  { path: '/validation', name: 'Validation', component: () => import('@/views/Validation.vue'), meta: { title: 'Model dan Validasi' } },
  { path: '/explorer', name: 'Explorer', component: () => import('@/views/Explorer.vue'), meta: { title: 'Data dan Variabel' } },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

router.afterEach((to) => {
  document.title = `${to.meta.title || ''} | Efisiensi dan Optimasi RMU`
})

export default router
