<template>
  <div>
    <div class="mb-5">
      <h1 class="section-title text-xl">Efisiensi RMU (DEA)</h1>
      <p class="section-sub">
        Skor efisiensi teknis DEA {{ dea.rts.toUpperCase() }} berorientasi {{ dea.orientation === 'input' ? 'input' : 'output' }}.
        Peringkat memecah seri RMU efisien dengan skor super-efisiensi CRS.
      </p>
    </div>

    <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
      <StatCard label="Rata-rata skor" :value="nf(dea.summary.mean, 3)" :sub="`simpangan baku ${nf(dea.summary.std, 3)}`" />
      <StatCard label="Median skor" :value="nf(dea.summary.median, 3)" :sub="`skor terendah ${nf(dea.summary.min, 3)}`" />
      <StatCard label="RMU efisien" :value="nf(dea.summary.n_efficient)" :sub="`${pc(dea.summary.n_efficient / dea.summary.n)} dari ${dea.summary.n} RMU`" />
      <StatCard label="Skala usaha tidak optimal" :value="nf(dea.summary.rts_counts.IRS + dea.summary.rts_counts.DRS)" :sub="`${dea.summary.rts_counts.IRS} terlalu kecil, ${dea.summary.rts_counts.DRS} terlalu besar`" />
    </div>

    <div class="grid lg:grid-cols-5 gap-4">
      <div class="card lg:col-span-3">
        <div class="flex flex-wrap items-end gap-3 mb-4">
          <div class="flex-1 min-w-[10rem]">
            <label class="field-label">Cari ID RMU</label>
            <input v-model="q" type="text" placeholder="Contoh: RMU012" class="select-field" />
          </div>
          <button class="btn-secondary" @click="exportCsv">Unduh CSV</button>
        </div>
        <div class="flex flex-wrap gap-1.5 mb-4">
          <button :class="['pill', cls === 'all' ? 'pill-active' : 'pill-inactive']" @click="cls = 'all'">Semua ({{ rows.length }})</button>
          <button v-for="k in CLASS_KEYS" :key="k" :class="['pill', cls === k ? 'pill-active' : 'pill-inactive']" @click="cls = k">
            {{ CLASS_META[k].label }} ({{ dea.summary.classes[k] }})
          </button>
        </div>
        <DataTable :columns="columns" :rows="filtered" :selected="store.selectedId" :default-sort="{ key: 'rank', dir: 'asc' }" @select="(r) => store.select(r.id)">
          <template #cell-score="{ row }">
            <div class="flex items-center justify-end gap-2">
              <div class="w-16 h-1.5 bg-gray-100 rounded-full overflow-hidden">
                <div class="h-full rounded-full" :style="{ width: `${row.score * 100}%`, background: CLASS_META[row.cls].color }"></div>
              </div>
              <span class="w-12 text-right">{{ nf(row.score, 3) }}</span>
            </div>
          </template>
          <template #cell-cls="{ row }"><span :class="CLASS_META[row.cls].badge">{{ CLASS_META[row.cls].label }}</span></template>
        </DataTable>
      </div>

      <div class="lg:col-span-2 space-y-4">
        <div v-if="sel" class="card">
          <div class="flex items-start justify-between gap-3 mb-3">
            <div>
              <h2 class="section-title mb-0">{{ sel.id }}</h2>
              <p class="text-xs text-gray-400">Peringkat {{ sel.dea.rank }} dari {{ dea.summary.n }}</p>
            </div>
            <span :class="CLASS_META[sel.dea.cls].badge">{{ CLASS_META[sel.dea.cls].label }}</span>
          </div>
          <div class="grid grid-cols-2 gap-3 mb-4">
            <StatCard :label="`Skor ${dea.rts.toUpperCase()} (target model)`" :value="nf(sel.dea.score, 3)" :sub="potential" />
            <StatCard label="Skor CRS" :value="nf(sel.dea.crs, 3)" :sub="`VRS ${nf(sel.dea.vrs, 3)}`" />
            <StatCard label="Efisiensi skala" :value="nf(sel.dea.se, 3)" :sub="RTS_LABEL[sel.dea.rts]" />
            <StatCard label="Menjadi patokan" :value="nf(sel.dea.bench)" :sub="sel.dea.bench ? 'RMU lain merujuk ke RMU ini' : 'belum menjadi acuan RMU lain'" />
          </div>

          <h3 class="text-sm font-semibold text-gray-800 mb-2">Input dan output dibanding rata-rata</h3>
          <apexchart type="bar" :options="compareOptions" :series="compareSeries" height="250" />

          <div class="overflow-x-auto mt-2">
            <table class="data-table">
              <thead><tr><th>Variabel</th><th class="text-right">RMU</th><th class="text-right">Rata-rata</th><th v-if="peerAvg" class="text-right">Patokan</th></tr></thead>
              <tbody>
                <tr v-for="v in vars" :key="v.key">
                  <td>{{ v.label }} <span class="text-xs text-gray-400">({{ v.unit }})</span></td>
                  <td class="text-right tabular-nums">{{ nf(sel.x[v.key], v.key === 'kapasitas_mesin' || v.key === 'beras_kepala' ? 2 : 1) }}</td>
                  <td class="text-right tabular-nums">{{ nf(means[v.key], v.key === 'kapasitas_mesin' || v.key === 'beras_kepala' ? 2 : 1) }}</td>
                  <td v-if="peerAvg" class="text-right tabular-nums">{{ nf(peerAvg[v.key], v.key === 'kapasitas_mesin' || v.key === 'beras_kepala' ? 2 : 1) }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <div v-if="sel.dea.peers.length" class="mt-4 pt-4 border-t border-gray-100">
            <h3 class="text-sm font-semibold text-gray-800 mb-2">RMU patokan (benchmark)</h3>
            <div class="flex flex-wrap gap-2">
              <button v-for="[pid, w] in sel.dea.peers" :key="pid" class="badge-eff cursor-pointer hover:opacity-80" @click="store.select(pid)">
                {{ pid }} ({{ pc(w, 0) }})
              </button>
            </div>
            <p class="text-xs text-gray-400 mt-2">Bobot menunjukkan kontribusi tiap RMU efisien pada target proyeksi. Klik untuk membuka RMU patokan.</p>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import StatCard from '@/components/StatCard.vue'
import DataTable from '@/components/DataTable.vue'
import { useDataStore, CLASS_META, CLASS_KEYS, RTS_LABEL } from '@/stores/dataStore'
import { nf, pc, downloadCsv } from '@/utils/format'
import { opts, COLORS } from '@/utils/chartConfig'

const store = useDataStore()
const dea = store.raw.dea
const q = ref('')
const cls = ref('all')
const sel = computed(() => store.selected)

const rows = computed(() => store.rmus.map((r) => ({
  id: r.id, rank: r.dea.rank, score: r.dea.score, cls: r.dea.cls, crs: r.dea.crs, se: r.dea.se, sup: r.dea.super, rts: r.dea.rts, bench: r.dea.bench, oof: r.oof,
})))
const filtered = computed(() => rows.value.filter((r) => (cls.value === 'all' || r.cls === cls.value) && (!q.value || r.id.toLowerCase().includes(q.value.trim().toLowerCase()))))

const columns = [
  { key: 'rank', label: 'Peringkat', align: 'right' },
  { key: 'id', label: 'ID RMU' },
  { key: 'score', label: 'Skor DEA', align: 'right' },
  { key: 'cls', label: 'Kelas', sortable: false },
  { key: 'crs', label: 'CRS', align: 'right', format: (v) => nf(v, 3) },
  { key: 'se', label: 'Skala', align: 'right', format: (v) => nf(v, 3) },
  { key: 'sup', label: 'Super CRS', align: 'right', format: (v) => nf(v, 3) },
  { key: 'bench', label: 'Patokan', align: 'right' },
]

function exportCsv() {
  downloadCsv('peringkat_efisiensi_rmu.csv', [
    { label: 'Peringkat', key: 'rank' }, { label: 'ID_RMU', key: 'id' }, { label: 'Skor_DEA', key: 'score' },
    { label: 'Kelas', value: (r) => CLASS_META[r.cls].label }, { label: 'Skor_CRS', key: 'crs' }, { label: 'Efisiensi_skala', key: 'se' }, { label: 'Super_efisiensi_CRS', key: 'sup' },
    { label: 'Skala_usaha', value: (r) => RTS_LABEL[r.rts] }, { label: 'Jumlah_dirujuk', key: 'bench' },
  ], [...filtered.value].sort((a, b) => a.rank - b.rank))
}

const vars = [...dea.inputs, ...dea.outputs]
const SHORT = { gkp: 'GKP', tenaga_kerja: 'Tenaga kerja', energi: 'Energi', kapasitas_mesin: 'Kapasitas', aset: 'Aset', beras: 'Beras', beras_kepala: 'Kepala', penerimaan: 'Penerimaan' }
const means = computed(() => Object.fromEntries(vars.map((v) => [v.key, store.rmus.reduce((s, r) => s + r.x[v.key], 0) / store.rmus.length])))

const peerAvg = computed(() => {
  const peers = sel.value?.dea.peers ?? []
  const sumW = peers.reduce((s, [, w]) => s + w, 0)
  if (!peers.length || !sumW) return null
  return Object.fromEntries(vars.map((v) => [v.key, peers.reduce((s, [id, w]) => s + w * (store.byId.get(id)?.x[v.key] ?? 0), 0) / sumW]))
})

const potential = computed(() => {
  const s = sel.value?.dea.score ?? 1
  if (s >= 1 - 1e-6) return 'berada pada frontier efisiensi'
  return dea.orientation === 'input' ? `potensi hemat input radial ${pc(1 - s)}` : `potensi tambah output radial ${pc(1 / s - 1)}`
})

// Rasio terhadap rata-rata seluruh RMU (1,00 = rata-rata)
const compareSeries = computed(() => {
  const s = [{ name: sel.value?.id ?? 'RMU', data: vars.map((v) => Number(((sel.value?.x[v.key] ?? 0) / means.value[v.key]).toFixed(3))) }]
  if (peerAvg.value) s.push({ name: 'Rata-rata patokan', data: vars.map((v) => Number((peerAvg.value[v.key] / means.value[v.key]).toFixed(3))) })
  return s
})
const compareOptions = computed(() => opts(250, {
  chart: { type: 'bar' },
  colors: [COLORS.teal, COLORS.blue],
  plotOptions: { bar: { columnWidth: '72%', borderRadius: 3 } },
  xaxis: { categories: vars.map((v) => SHORT[v.key] ?? v.label), labels: { rotate: -35, rotateAlways: true, style: { fontSize: '10px' } } },
  yaxis: { labels: { formatter: (v) => nf(v, 1) }, title: { text: 'Rasio terhadap rata-rata' } },
  annotations: { yaxis: [{ y: 1, borderColor: '#B4B2A9', strokeDashArray: 4 }] },
  tooltip: { y: { formatter: (v) => `${nf(v, 2)} kali rata-rata` } },
}))
</script>
