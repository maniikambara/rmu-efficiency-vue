<template>
  <div>
    <div class="mb-5">
      <h1 class="section-title text-xl">Data dan Variabel</h1>
      <p class="section-sub">Telusuri data RMU hasil pengolahan, peran tiap variabel kuesioner pada model, dan laporan kualitas data.</p>
    </div>

    <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
      <StatCard label="RMU dianalisis" :value="nf(store.meta.n_rmu)" :sub="`${nf(quality.summary.n_rows)} baris terbaca`" />
      <StatCard label="Kolom kuesioner" :value="nf(raw.length)" :sub="`${roleCount.fitur} dipakai sebagai fitur`" />
      <StatCard label="Variabel DEA" :value="nf(roleCount.dea_input + roleCount.dea_output)" :sub="`${roleCount.dea_input} kolom input, ${roleCount.dea_output} kolom output`" />
      <StatCard label="Dikecualikan" :value="nf(roleCount.dikecualikan)" sub="bukan fitur dan bukan variabel DEA" />
    </div>

    <div class="flex flex-wrap gap-1.5 mb-4">
      <button v-for="t in tabs" :key="t.id" @click="tab = t.id" :class="['tab-btn', tab === t.id ? 'tab-active' : 'tab-inactive']">{{ t.label }}</button>
    </div>

    <!-- Data RMU -->
    <div v-if="tab === 'data'" class="card">
      <div class="flex flex-wrap items-end gap-3 mb-4">
        <div class="flex-1 min-w-[10rem]">
          <label class="field-label">Cari ID RMU</label>
          <input v-model="q" type="text" placeholder="Contoh: RMU012" class="select-field" />
        </div>
        <button class="btn-secondary" @click="exportCsv">Unduh CSV</button>
      </div>
      <DataTable :columns="dataCols" :rows="dataRows" :page-size="12" :default-sort="{ key: 'rank', dir: 'asc' }" @select="(r) => { store.select(r.id) }" :selected="store.selectedId">
        <template #cell-cls="{ row }"><span :class="CLASS_META[row.cls].badge">{{ CLASS_META[row.cls].label }}</span></template>
      </DataTable>
      <p class="text-xs text-gray-400 mt-3">Satuan telah disamakan: GKP ton/tahun, energi, aset, dan penerimaan dalam Rp juta, kapasitas mesin ton beras/jam, beras kepala persen.</p>
    </div>

    <!-- Variabel -->
    <div v-if="tab === 'vars'" class="card">
      <div class="flex flex-wrap items-end gap-3 mb-3">
        <div class="flex-1 min-w-[10rem]">
          <label class="field-label">Cari kolom</label>
          <input v-model="vq" type="text" placeholder="Contoh: dryer" class="select-field" />
        </div>
      </div>
      <div class="flex flex-wrap gap-1.5 mb-4">
        <button :class="['pill', role === 'all' ? 'pill-active' : 'pill-inactive']" @click="role = 'all'">Semua ({{ raw.length }})</button>
        <button v-for="(m, k) in ROLE_META" :key="k" :class="['pill', role === k ? 'pill-active' : 'pill-inactive']" @click="role = k">{{ m.label }} ({{ roleCount[k] }})</button>
      </div>
      <DataTable :columns="varCols" :rows="varRows" row-key="key" :page-size="14">
        <template #cell-role="{ row }"><span :class="ROLE_META[row.role].badge">{{ ROLE_META[row.role].label }}</span></template>
      </DataTable>
      <div v-if="dropped.length" class="mt-4 pt-4 border-t border-gray-100 text-xs text-gray-500">
        <p class="font-medium text-gray-700 mb-1">Faktor dibuang otomatis</p>
        <p v-for="d in dropped" :key="d.key">{{ d.label }}: {{ d.alasan }}.</p>
      </div>
    </div>

    <!-- Kualitas -->
    <div v-if="tab === 'quality'">
      <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
        <StatCard label="Valid untuk DEA" :value="nf(quality.summary.n_dea_valid)" :sub="`${quality.summary.n_dea_excluded} dikeluarkan`" />
        <StatCard label="Sel kosong" :value="nf(quality.summary.missing_cells)" sub="pada kolom kuesioner terpetakan" />
        <StatCard label="Perlu ditinjau" :value="nf(checks.filter((c) => c.severity === 'warning').length)" sub="pemeriksaan bertanda peringatan" />
        <StatCard label="Catatan info" :value="nf(checks.filter((c) => c.severity === 'info').length)" sub="temuan yang ditangani otomatis" />
      </div>
      <div class="card">
        <h2 class="section-title">Pemeriksaan Kualitas Data</h2>
        <p class="section-sub">Konsistensi internal kuesioner. Peringatan sebaiknya ditinjau dan diperbaiki pada data sumber sebelum hasil dipakai.</p>
        <ul class="divide-y divide-gray-50">
          <li v-for="c in checks" :key="c.key" class="py-3 flex items-start gap-3">
            <span :class="SEV[c.severity].badge" class="mt-0.5 flex-shrink-0 w-16 justify-center">{{ SEV[c.severity].label }}</span>
            <div class="min-w-0">
              <p class="text-sm text-gray-800">{{ c.label }}</p>
              <p class="text-xs text-gray-500">
                {{ nf(c.count) }} dari {{ nf(c.total) }}<span v-if="c.detail">. {{ c.detail }}</span>
              </p>
            </div>
          </li>
        </ul>
        <div v-if="quality.notes.length" class="mt-4 pt-4 border-t border-gray-100 text-xs text-gray-500 space-y-1">
          <p class="font-medium text-gray-700">Catatan pembersihan</p>
          <p v-for="n in quality.notes" :key="n">{{ n }}</p>
        </div>
        <div v-if="quality.dea_excluded.length" class="mt-4 pt-4 border-t border-gray-100 text-xs text-gray-500">
          <p class="font-medium text-gray-700 mb-1">RMU dikeluarkan dari DEA</p>
          <p v-for="e in quality.dea_excluded" :key="e.id">{{ e.id }}: {{ e.variabel.join(', ') }} kosong atau tidak positif</p>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import StatCard from '@/components/StatCard.vue'
import DataTable from '@/components/DataTable.vue'
import { useDataStore, CLASS_META, ROLE_META } from '@/stores/dataStore'
import { nf, downloadCsv } from '@/utils/format'

const store = useDataStore()
const quality = store.raw.quality
const raw = store.raw.variables.raw
const dropped = store.raw.variables.dropped
const tab = ref('data')
const tabs = [
  { id: 'data', label: 'Data RMU' },
  { id: 'vars', label: 'Variabel' },
  { id: 'quality', label: 'Kualitas Data' },
]

// Data RMU
const q = ref('')
const dataRows = computed(() => store.rmus
  .filter((r) => !q.value || r.id.toLowerCase().includes(q.value.trim().toLowerCase()))
  .map((r) => ({ id: r.id, rank: r.dea.rank, score: r.dea.score, cls: r.dea.cls, ...r.x, pred: r.pred, delta: r.ga.delta })))
const dataCols = [
  { key: 'id', label: 'ID RMU' },
  { key: 'rank', label: 'Peringkat', align: 'right' },
  { key: 'score', label: 'Skor DEA', align: 'right', format: (v) => nf(v, 3) },
  { key: 'cls', label: 'Kelas', sortable: false },
  { key: 'gkp', label: 'GKP', align: 'right', format: (v) => nf(v, 1) },
  { key: 'tenaga_kerja', label: 'Tenaga kerja', align: 'right', format: (v) => nf(v) },
  { key: 'energi', label: 'Energi', align: 'right', format: (v) => nf(v, 1) },
  { key: 'kapasitas_mesin', label: 'Kapasitas', align: 'right', format: (v) => nf(v, 2) },
  { key: 'aset', label: 'Aset', align: 'right', format: (v) => nf(v) },
  { key: 'beras', label: 'Beras', align: 'right', format: (v) => nf(v, 1) },
  { key: 'beras_kepala', label: 'Kepala', align: 'right', format: (v) => nf(v, 1) },
  { key: 'penerimaan', label: 'Penerimaan', align: 'right', format: (v) => nf(v) },
  { key: 'pred', label: 'Prediksi', align: 'right', format: (v) => nf(v, 3) },
]
function exportCsv() {
  downloadCsv('data_rmu_hasil_analisis.csv', [
    { label: 'ID_RMU', key: 'id' }, { label: 'Peringkat', key: 'rank' }, { label: 'Skor_DEA', key: 'score' }, { label: 'Kelas', value: (r) => CLASS_META[r.cls].label },
    ...store.raw.dea.inputs.concat(store.raw.dea.outputs).map((v) => ({ label: `${v.key} (${v.unit})`, key: v.key })),
    { label: 'Prediksi_model', key: 'pred' }, { label: 'Kenaikan_GA', key: 'delta' },
  ], dataRows.value)
}

// Variabel
const role = ref('all')
const vq = ref('')
const roleCount = computed(() => {
  const c = { id: 0, dea_input: 0, dea_output: 0, fitur: 0, dikecualikan: 0 }
  raw.forEach((r) => { c[r.role] += 1 })
  return c
})
const groupName = (k) => store.groupMap[k]?.label ?? ({ dea: 'Variabel DEA', id: 'Pengenal', dikecualikan: 'Dikecualikan' }[k] ?? k)
const varRows = computed(() => raw
  .filter((r) => (role.value === 'all' || r.role === role.value) && (!vq.value || r.header.toLowerCase().includes(vq.value.trim().toLowerCase())))
  .map((r) => ({ ...r, groupLabel: groupName(r.group) })))
const varCols = [
  { key: 'header', label: 'Kolom kuesioner' },
  { key: 'role', label: 'Peran', sortable: false },
  { key: 'groupLabel', label: 'Kelompok' },
  { key: 'note', label: 'Keterangan' },
]

// Kualitas
const SEV = {
  warning: { label: 'Ditinjau', badge: 'badge-kurang' },
  info: { label: 'Info', badge: 'badge-cukup' },
  ok: { label: 'Lolos', badge: 'badge-eff' },
}
const order = { warning: 0, info: 1, ok: 2 }
const checks = computed(() => [...quality.checks].sort((a, b) => order[a.severity] - order[b.severity]))
</script>
