<template>
  <div v-if="meta.synthetic || !store.reliable" class="space-y-3 mb-5">
    <div v-if="meta.synthetic" class="rounded-xl border border-amber-500/30 bg-amber-50 p-4 text-sm text-gray-800">
      <strong class="font-semibold">Data simulasi.</strong>
      Berkas {{ meta.source_file }} bukan hasil survei lapangan, sehingga seluruh angka pada dashboard hanya contoh pengolahan.
      Ganti dengan data responden sebenarnya lalu jalankan <code class="px-1 rounded bg-white/70">npm run build-data</code>.
    </div>
    <div v-if="!store.reliable" :class="['rounded-xl border p-4 text-sm', VERDICT_META[store.verdict.grade]?.box]">
      <strong class="font-semibold">Status validitas model: {{ store.verdict.label }}.</strong>
      {{ store.verdict.text }}
      <router-link v-if="$route.path !== '/validation'" to="/validation" class="underline underline-offset-2 font-medium">Lihat detail validasi</router-link>
    </div>
  </div>
</template>

<script setup>
import { useDataStore, VERDICT_META } from '@/stores/dataStore'

const store = useDataStore()
const meta = store.meta
</script>
