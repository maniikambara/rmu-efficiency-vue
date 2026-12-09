<template>
  <div>
    <div class="mb-5">
      <h1 class="section-title text-xl">Ringkasan Efisiensi RMU</h1>
      <p class="section-sub">
        Hasil analisis {{ nf(summary.n) }} RMU: skor efisiensi DEA, faktor berpengaruh (SHAP), dan rekomendasi kombinasi parameter (Genetic Algorithm).
      </p>
    </div>

    <ValidityBanner />

    <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
      <StatCard label="Jumlah RMU" :value="nf(summary.n)" :sub="`${store.meta.n_features} fitur dari ${store.meta.n_factors} faktor`" />
      <StatCard :label="`Rata-rata skor DEA ${dea.rts.toUpperCase()}`" :value="nf(summary.mean, 3)" :sub="`median ${nf(summary.median, 3)}, terendah ${nf(summary.min, 3)}`" />
      <StatCard label="RMU efisien" :value="nf(summary.n_efficient)" :sub="`${pc(summary.n_efficient / summary.n)} dari seluruh RMU`" />
      <StatCard label="R² validasi silang" :value="nf(store.cvMain?.r2, 3)" :sub="`Status model: ${store.verdict.label}`" />
    </div>

    <div class="grid lg:grid-cols-5 gap-4 mb-5">
      <div class="card lg:col-span-3">
        <h2 class="section-title">Sebaran Skor Efisiensi</h2>
        <p class="section-sub">Jumlah RMU per rentang skor DEA. Batang hijau adalah RMU efisien (skor 1,00).</p>
        <apexchart type="bar" :options="histOptions" :series="histSeries" height="280" />
      </div>
      <div class="card lg:col-span-2">
        <h2 class="section-title">Kelas Efisiensi</h2>
        <p class="section-sub">Batas kelas: {{ nf(dea.thresholds.high, 2) }} dan {{ nf(dea.thresholds.mid, 2) }}.</p>
        <div class="flex items-center gap-4">
          <div class="w-40 flex-shrink-0">
            <apexchart type="donut" :options="donut" :series="classCounts" height="170" />
          </div>
          <ul class="flex-1 space-y-2 text-sm">
            <li v-for="(k, i) in CLASS_KEYS" :key="k" class="flex items-center justify-between gap-2">
              <span class="flex items-center gap-2">
                <span class="w-2.5 h-2.5 rounded-full" :style="{ background: CLASS_META[k].color }"></span>
                {{ CLASS_META[k].label }}
              </span>
              <span class="text-gray-500 tabular-nums">{{ classCounts[i] }} ({{ pc(classCounts[i] / summary.n, 0) }})</span>
            </li>
          </ul>
        </div>
        <div class="mt-4 pt-4 border-t border-gray-100 text-xs text-gray-500 space-y-1">
          <p v-for="(v, k) in summary.rts_counts" :key="k"><span class="font-medium text-gray-700">{{ k }}</span>: {{ v }} RMU, {{ RTS_LABEL[k].toLowerCase() }}</p>
        </div>
      </div>
    </div>

    <div class="grid lg:grid-cols-5 gap-4 mb-5">
      <div class="card lg:col-span-3">
        <h2 class="section-title">Faktor Paling Berpengaruh</h2>
        <p class="section-sub">Rata-rata nilai absolut SHAP terhadap skor efisiensi. Warna menunjukkan kelompok faktor.</p>
        <apexchart type="bar" :options="factorOptions" :series="factorSeries" height="300" />
      </div>
      <div class="card lg:col-span-2">
        <h2 class="section-title">Alur Analisis</h2>
        <p class="section-sub">Ringkasan hasil tiap tahap pipeline.</p>
        <ol class="relative border-l border-gray-100 ml-3 space-y-4">
          <li v-for="(s, i) in steps" :key="s.title" class="pl-6 relative">
            <span class="absolute -left-3 top-0 w-6 h-6 rounded-full bg-teal-50 text-teal-700 text-xs font-semibold flex items-center justify-center">{{ i + 1 }}</span>
            <p class="text-sm font-medium text-gray-800">{{ s.title }}</p>
            <p class="text-xs text-gray-500">{{ s.detail }}</p>
          </li>
        </ol>
      </div>
    </div>

    <div class="grid lg:grid-cols-2 gap-4">
      <div class="card">
        <h2 class="section-title">10 RMU Teratas</h2>
        <p class="section-sub">Peringkat DEA tertinggi. Klik baris untuk melihat rincian.</p>
        <DataTable :columns="cols" :rows="top" :page-size="10" @select="open">
          <template #cell-cls="{ row }"><span :class="CLASS_META[row.cls].badge">{{ CLASS_META[row.cls].label }}</span></template>
        </DataTable>
      </div>
      <div class="card">
        <h2 class="section-title">10 RMU Terendah</h2>
        <p class="section-sub">Peringkat DEA terendah, kandidat utama untuk perbaikan.</p>
        <DataTable :columns="cols" :rows="bottom" :page-size="10" @select="open">
          <template #cell-cls="{ row }"><span :class="CLASS_META[row.cls].badge">{{ CLASS_META[row.cls].label }}</span></template>
        </DataTable>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import StatCard from '@/components/StatCard.vue'
import DataTable from '@/components/DataTable.vue'
import ValidityBanner from '@/components/ValidityBanner.vue'
import { useDataStore, CLASS_META, CLASS_KEYS, RTS_LABEL } from '@/stores/dataStore'
import { nf, pc, histogram, short } from '@/utils/format'
import { opts, donutOptions, COLORS } from '@/utils/chartConfig'

const store = useDataStore()
const router = useRouter()
const dea = store.raw.dea
const summary = dea.summary

// Histogram skor: RMU efisien (skor 1) dipisah menjadi batang tersendiri
const hist = computed(() => {
  const below = store.rmus.map((r) => r.dea.score).filter((s) => s < 1 - 1e-6)
  const h = below.length ? histogram(below, 0.05, Math.min(...below), 1) : { counts: [], labels: [], edges: [] }
  const labels = h.edges.map((e) => `${nf(e, 2)} sampai ${nf(e + 0.05, 2)}`)
  return { labels: [...labels, '1,00'], counts: [...h.counts, summary.n_efficient] }
})
const histSeries = computed(() => [{ name: 'Jumlah RMU', data: hist.value.counts }])
const histOptions = computed(() => opts(280, {
  chart: { type: 'bar' },
  plotOptions: { bar: { columnWidth: '70%', borderRadius: 3, distributed: true } },
  colors: hist.value.counts.map((_, i) => (i === hist.value.counts.length - 1 ? COLORS.teal : COLORS.blue)),
  legend: { show: false },
  xaxis: { categories: hist.value.labels, labels: { rotate: -35, rotateAlways: hist.value.labels.length > 6, style: { fontSize: '10px' } } },
  yaxis: { title: { text: 'Jumlah RMU' }, labels: { formatter: (v) => nf(v) } },
  tooltip: { y: { formatter: (v) => `${nf(v)} RMU` } },
}))

const classCounts = computed(() => CLASS_KEYS.map((k) => summary.classes[k]))
const donut = computed(() => donutOptions(CLASS_KEYS.map((k) => CLASS_META[k].label), CLASS_KEYS.map((k) => CLASS_META[k].color), (v) => `${nf(v)} RMU`))

const topFactors = computed(() => store.factors.slice(0, 8))
const factorSeries = computed(() => [{ name: 'Rata-rata |SHAP|', data: topFactors.value.map((f) => Number(f.importance.toFixed(5))) }])
const factorOptions = computed(() => opts(300, {
  chart: { type: 'bar' },
  plotOptions: { bar: { horizontal: true, borderRadius: 3, barHeight: '62%', distributed: true } },
  colors: topFactors.value.map((f) => store.groupMap[f.group]?.color ?? COLORS.gray),
  legend: { show: false },
  xaxis: { categories: topFactors.value.map((f) => short(f.label, 38)), labels: { formatter: (v) => nf(v, 3) } },
  tooltip: { y: { formatter: (v) => `${nf(v, 4)} poin skor` } },
}))

const steps = computed(() => {
  const ga = store.raw.ga.summary
  return [
    { title: 'Data kuesioner', detail: `${nf(summary.n)} RMU, ${store.meta.n_features} fitur model dari ${store.meta.n_factors} faktor` },
    { title: 'DEA', detail: `${summary.n_efficient} RMU efisien, rata-rata skor ${nf(summary.mean, 3)}` },
    { title: store.modelLabel, detail: `R² validasi silang ${nf(store.cvMain?.r2, 3)}, status ${store.verdict.label.toLowerCase()}` },
    { title: 'SHAP', detail: `Faktor teratas: ${store.factors[0]?.label}` },
    { title: 'Genetic Algorithm', detail: store.verdict.grade === 'tidak_valid' ? 'Rekomendasi ditahan karena model belum valid' : `${ga.n_with_changes} RMU memiliki rekomendasi, kenaikan prediksi rata-rata ${nf(ga.mean_delta, 3)}` },
  ]
})

const cols = [
  { key: 'rank', label: 'Peringkat', align: 'right' },
  { key: 'id', label: 'ID RMU' },
  { key: 'score', label: 'Skor', align: 'right', format: (v) => nf(v, 3) },
  { key: 'cls', label: 'Kelas', sortable: false },
]
const toRow = (r) => ({ id: r.id, rank: r.dea.rank, score: r.dea.score, cls: r.dea.cls })
const top = computed(() => store.ranked.slice(0, 10).map(toRow))
const bottom = computed(() => store.ranked.slice(-10).reverse().map(toRow))

function open(row) {
  store.select(row.id)
  router.push('/efficiency')
}
</script>
