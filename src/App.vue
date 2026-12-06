<template>
  <div class="flex h-screen overflow-hidden bg-gray-50">
    <!-- Sidebar -->
    <aside
      :class="['flex flex-col flex-shrink-0 transition-all duration-300 bg-white border-r border-gray-100 shadow-sm z-20',
        sidebarOpen ? 'w-60' : 'w-16']"
    >
      <!-- Brand -->
      <div class="flex items-center gap-3 px-4 py-5 border-b border-gray-100">
        <div class="w-8 h-8 rounded-lg bg-teal-500 flex items-center justify-center flex-shrink-0">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <ellipse cx="12" cy="8" rx="2.4" ry="4.4" />
            <ellipse cx="7" cy="11" rx="2" ry="4" transform="rotate(-30 7 11)" />
            <ellipse cx="17" cy="11" rx="2" ry="4" transform="rotate(30 17 11)" />
            <path d="M12 13.5V21" />
          </svg>
        </div>
        <div v-if="sidebarOpen" class="overflow-hidden">
          <p class="text-xs text-gray-400 uppercase tracking-wide leading-none mb-0.5">Pendukung Keputusan</p>
          <p class="text-sm font-semibold text-gray-800 leading-tight">Efisiensi RMU</p>
        </div>
      </div>

      <!-- Nav -->
      <nav class="flex-1 py-3 px-2 overflow-y-auto">
        <router-link
          v-for="item in navItems" :key="item.to"
          :to="item.to"
          :class="['flex items-center gap-3 px-3 py-2.5 rounded-lg mb-1 text-sm font-medium transition-colors group',
            $route.path === item.to
              ? 'bg-teal-50 text-teal-700'
              : 'text-gray-500 hover:text-gray-800 hover:bg-gray-50']"
        >
          <span class="flex-shrink-0 w-5 h-5 flex items-center justify-center" v-html="item.icon"></span>
          <span v-if="sidebarOpen" class="truncate">{{ item.label }}</span>
        </router-link>
      </nav>

      <!-- Info data -->
      <div v-if="sidebarOpen && store.raw" class="px-3 pb-4 border-t border-gray-100 pt-3">
        <p class="text-xs text-gray-400 uppercase tracking-wide mb-2">Sumber data</p>
        <p class="text-xs text-gray-700 font-medium truncate" :title="store.meta.source_file">{{ store.meta.source_file }}</p>
        <p class="text-xs text-gray-400 mt-0.5">{{ store.meta.n_rmu }} RMU, {{ store.meta.n_features }} fitur</p>
        <div class="mt-2 flex items-center gap-2">
          <span :class="VERDICT_META[store.verdict.grade]?.badge">Model: {{ store.verdict.label }}</span>
        </div>
        <p v-if="store.meta.synthetic" class="mt-2 text-xs text-amber-700">Data simulasi</p>
      </div>

      <!-- Toggle sidebar -->
      <button
        @click="sidebarOpen = !sidebarOpen"
        class="flex items-center justify-center h-10 border-t border-gray-100 text-gray-400 hover:text-gray-600 hover:bg-gray-50 transition-colors"
        :title="sidebarOpen ? 'Tutup sidebar' : 'Buka sidebar'"
      >
        <svg :class="['w-4 h-4 transition-transform', sidebarOpen ? '' : 'rotate-180']" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <polyline points="15 18 9 12 15 6" />
        </svg>
      </button>
    </aside>

    <!-- Main content -->
    <main class="flex-1 overflow-y-auto">
      <!-- Mobile header -->
      <div class="md:hidden flex items-center gap-3 px-4 py-3 bg-white border-b border-gray-100 sticky top-0 z-10">
        <button @click="sidebarOpen = !sidebarOpen" class="text-gray-500">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="3" y1="6" x2="21" y2="6" /><line x1="3" y1="12" x2="21" y2="12" /><line x1="3" y1="18" x2="21" y2="18" /></svg>
        </button>
        <span class="text-sm font-semibold text-gray-800">Efisiensi RMU</span>
      </div>

      <div v-if="store.loading" class="flex items-center justify-center h-full">
        <div class="text-center">
          <div class="w-10 h-10 border-4 border-teal-500 border-t-transparent rounded-full animate-spin mx-auto mb-3"></div>
          <p class="text-sm text-gray-500">Memuat hasil analisis...</p>
        </div>
      </div>

      <div v-else-if="store.error" class="flex items-center justify-center h-full">
        <div class="text-center max-w-sm">
          <p class="text-red-600 font-medium mb-2">Gagal memuat data</p>
          <p class="text-sm text-gray-500">{{ store.error }}</p>
          <p class="text-xs text-gray-400 mt-2">Pastikan berkas public/data.json ada. Buat dengan menjalankan <code>npm run build-data</code>.</p>
          <button @click="store.loadData()" class="btn-primary mt-4">Coba Lagi</button>
        </div>
      </div>

      <router-view v-else-if="store.raw" class="p-5 md:p-6 max-w-screen-xl mx-auto" />
    </main>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { useDataStore, VERDICT_META } from '@/stores/dataStore'

const store = useDataStore()
const sidebarOpen = ref(typeof window === 'undefined' || window.innerWidth >= 768)

const svg = (inner) => `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${inner}</svg>`

const navItems = [
  { to: '/dashboard', label: 'Dashboard', icon: svg('<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>') },
  { to: '/efficiency', label: 'Efisiensi DEA', icon: svg('<line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/>') },
  { to: '/factors', label: 'Faktor Berpengaruh', icon: svg('<line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/>') },
  { to: '/recommendation', label: 'Rekomendasi GA', icon: svg('<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="4"/><line x1="12" y1="1" x2="12" y2="4"/><line x1="12" y1="20" x2="12" y2="23"/><line x1="1" y1="12" x2="4" y2="12"/><line x1="20" y1="12" x2="23" y2="12"/>') },
  { to: '/validation', label: 'Model dan Validasi', icon: svg('<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>') },
  { to: '/explorer', label: 'Data dan Variabel', icon: svg('<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/>') },
]

onMounted(() => {
  store.loadData()
})
</script>
