<template>
  <div>
    <div class="mb-5">
      <h1 class="section-title text-xl">Faktor yang Berpengaruh terhadap Efisiensi</h1>
      <p class="section-sub">
        Analisis SHAP pada model {{ store.modelLabel }}. Nilai SHAP menunjukkan seberapa besar tiap faktor menaikkan atau menurunkan prediksi skor efisiensi.
        Hubungan ini bersifat asosiasi, bukan sebab akibat.
      </p>
    </div>

    <ValidityBanner />

    <div class="flex flex-wrap gap-1.5 mb-4">
      <button v-for="t in tabs" :key="t.id" @click="tab = t.id" :class="['tab-btn', tab === t.id ? 'tab-active' : 'tab-inactive']">{{ t.label }}</button>
    </div>

    <!-- Peringkat faktor -->
    <div v-if="tab === 'rank'">
      <div class="grid lg:grid-cols-5 gap-4 mb-4">
        <div class="card lg:col-span-3">
          <div class="flex items-start justify-between gap-3 mb-1">
            <div>
              <h2 class="section-title">Peringkat Faktor</h2>
              <p class="section-sub mb-0">Rata-rata nilai absolut SHAP, dalam poin skor efisiensi.</p>
            </div>
            <select v-model.number="topN" class="select-field w-28 text-xs">
              <option v-for="n in [10, 15, 20, 30]" :key="n" :value="n">Top {{ n }}</option>
            </select>
          </div>
          <apexchart type="bar" :options="rankOptions" :series="rankSeries" :height="Math.max(260, topN * 26 + 40)" />
        </div>
        <div class="card lg:col-span-2">
          <h2 class="section-title">Kontribusi per Kelompok</h2>
          <p class="section-sub">Jumlah pengaruh faktor pada tiap kelompok variabel.</p>
          <apexchart type="bar" :options="groupOptions" :series="groupSeries" height="320" />
          <p class="text-xs text-gray-400 mt-1">Stabilitas peringkat antar lipatan validasi silang: {{ shap.rank_stability === null ? 'tidak tersedia' : `korelasi Spearman ${nf(shap.rank_stability, 2)}` }}.</p>
        </div>
      </div>

      <div class="card">
        <h2 class="section-title">Seluruh Faktor</h2>
        <p class="section-sub">Simpangan menunjukkan variasi pentingnya faktor antar model lipatan validasi silang. Simpangan besar berarti peringkat faktor belum stabil.</p>
        <div class="flex flex-wrap gap-1.5 mb-4">
          <button :class="['pill', grp === 'all' ? 'pill-active' : 'pill-inactive']" @click="grp = 'all'">Semua ({{ factors.length }})</button>
          <button v-for="g in store.groups" :key="g.key" :class="['pill', grp === g.key ? 'pill-active' : 'pill-inactive']" @click="grp = g.key">
            {{ g.label }} ({{ factors.filter((f) => f.group === g.key).length }})
          </button>
        </div>
        <DataTable :columns="factorCols" :rows="factorRows" row-key="key" :page-size="12" :default-sort="{ key: 'rank', dir: 'asc' }">
          <template #cell-label="{ row }">
            <span class="inline-flex items-center gap-2">
              <span class="w-2 h-2 rounded-full flex-shrink-0" :style="{ background: store.groupMap[row.group]?.color }"></span>{{ row.label }}
            </span>
          </template>
          <template #cell-controllable="{ row }"><span :class="row.controllable ? 'badge-eff' : 'badge-neutral'">{{ row.controllable ? 'Dapat diubah' : 'Konteks' }}</span></template>
        </DataTable>
      </div>
    </div>

    <!-- Sebaran SHAP -->
    <div v-if="tab === 'swarm'" class="card">
      <h2 class="section-title">Sebaran Nilai SHAP per RMU</h2>
      <p class="section-sub">
        Setiap titik adalah satu RMU. Posisi horizontal menunjukkan dampak faktor pada prediksi (kanan menaikkan, kiri menurunkan).
        Warna menunjukkan nilai faktor pada RMU tersebut; faktor kategorik diberi warna abu-abu.
      </p>
      <apexchart type="scatter" :options="swarm.options" :series="swarm.series" :height="swarm.height" />
    </div>

    <!-- Dependensi -->
    <div v-if="tab === 'dep'" class="card">
      <div class="grid sm:grid-cols-2 gap-3 mb-4">
        <div>
          <label class="field-label">Faktor</label>
          <select v-model="depKey" class="select-field">
            <option v-for="f in factors" :key="f.key" :value="f.key">{{ f.rank }}. {{ f.label }}</option>
          </select>
        </div>
        <div class="flex items-end text-xs text-gray-500">
          <p>Kelompok {{ store.groupMap[depF.group]?.label.toLowerCase() }}. Rata-rata |SHAP| {{ nf(depF.importance, 4) }} ({{ pc(depF.share) }} dari total).</p>
        </div>
      </div>
      <apexchart :key="depKey" :type="dep.type" :options="dep.options" :series="dep.series" :height="dep.height" />
      <p class="text-xs text-gray-400 mt-2">Sumbu vertikal adalah kontribusi faktor terhadap prediksi skor efisiensi relatif terhadap nilai dasar {{ nf(shap.base, 3) }}.</p>
    </div>

    <!-- Per RMU -->
    <div v-if="tab === 'local'">
      <div class="card mb-4">
        <div class="grid sm:grid-cols-3 gap-3 items-end">
          <RmuSelect :model-value="store.selectedId" @update:model-value="store.select" />
          <p class="sm:col-span-2 text-xs text-gray-500">Penjelasan lokal: bagaimana tiap faktor menggeser prediksi RMU terpilih dari nilai dasar rata-rata model.</p>
        </div>
      </div>
      <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
        <StatCard label="Nilai dasar model" :value="nf(shap.base, 3)" sub="rata-rata prediksi seluruh RMU" />
        <StatCard label="Prediksi model" :value="nf(rmu.pred, 3)" :sub="`selisih dari nilai dasar ${diff(rmu.pred - shap.base)}`" />
        <StatCard label="Skor DEA aktual" :value="nf(rmu.dea.score, 3)" :sub="`peringkat ${rmu.dea.rank}`" />
        <StatCard label="Faktor menaikkan" :value="`${local.filter((l) => l.phi > 0).length} dari ${local.length}`" :sub="`${local.filter((l) => l.phi < 0).length} menurunkan skor`" />
      </div>
      <div class="grid lg:grid-cols-5 gap-4">
        <div class="card lg:col-span-3">
          <h2 class="section-title">Kontribusi Faktor untuk {{ rmu.id }}</h2>
          <p class="section-sub">12 faktor dengan pengaruh terbesar pada RMU ini.</p>
          <apexchart type="bar" :options="localOptions" :series="localSeries" height="400" />
        </div>
        <div class="card lg:col-span-2">
          <h2 class="section-title">Nilai Faktor</h2>
          <p class="section-sub">Kondisi RMU pada faktor tersebut.</p>
          <div class="overflow-x-auto">
            <table class="data-table">
              <thead><tr><th>Faktor</th><th>Nilai RMU</th><th class="text-right">SHAP</th></tr></thead>
              <tbody>
                <tr v-for="l in localTop" :key="l.f.key">
                  <td>{{ l.f.label }}</td>
                  <td class="whitespace-nowrap">{{ formatFactorValue(l.f, l.code) }}</td>
                  <td :class="['text-right tabular-nums', l.phi >= 0 ? 'text-teal-700' : 'text-red-700']">{{ diff(l.phi, 4) }}</td>
                </tr>
              </tbody>
            </table>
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
import RmuSelect from '@/components/RmuSelect.vue'
import ValidityBanner from '@/components/ValidityBanner.vue'
import { useDataStore } from '@/stores/dataStore'
import { nf, pc, short, formatFactorValue, BULAN } from '@/utils/format'
import { opts, COLORS } from '@/utils/chartConfig'

const store = useDataStore()
const shap = store.shap
const factors = store.factors
const tab = ref('rank')
const tabs = [
  { id: 'rank', label: 'Peringkat Faktor' },
  { id: 'swarm', label: 'Sebaran SHAP' },
  { id: 'dep', label: 'Dependensi' },
  { id: 'local', label: 'Per RMU' },
]
const gcolor = (key) => store.groupMap[key]?.color ?? COLORS.gray
const diff = (v, d = 3) => `${v >= 0 ? '+' : '-'}${nf(Math.abs(v), d)}`

// Peringkat
const topN = ref(15)
const grp = ref('all')
const top = computed(() => factors.slice(0, topN.value))
const rankSeries = computed(() => [{ name: 'Rata-rata |SHAP|', data: top.value.map((f) => Number(f.importance.toFixed(5))) }])
const rankOptions = computed(() => opts(300, {
  chart: { type: 'bar' },
  plotOptions: { bar: { horizontal: true, borderRadius: 3, barHeight: '66%', distributed: true } },
  colors: top.value.map((f) => gcolor(f.group)),
  legend: { show: false },
  xaxis: { categories: top.value.map((f) => short(f.label, 42)), labels: { formatter: (v) => nf(v, 3) } },
  tooltip: {
    custom: ({ dataPointIndex }) => {
      const f = top.value[dataPointIndex]
      return `<div style="padding:8px 12px;font-size:12px"><div style="font-weight:600;margin-bottom:4px">${f.label}</div>`
        + `<div>Kelompok: ${store.groupMap[f.group]?.label}</div><div>Rata-rata |SHAP|: ${nf(f.importance, 4)}</div>`
        + `<div>Kontribusi: ${pc(f.share)}</div><div>Simpangan antar lipatan: ${nf(f.std, 4)}</div></div>`
    },
  },
}))
const groupSeries = computed(() => [{ name: 'Kontribusi', data: shap.groups.map((g) => Number(g.importance.toFixed(5))) }])
const groupOptions = computed(() => opts(320, {
  chart: { type: 'bar' },
  plotOptions: { bar: { horizontal: true, borderRadius: 3, barHeight: '62%', distributed: true } },
  colors: shap.groups.map((g) => g.color),
  legend: { show: false },
  xaxis: { categories: shap.groups.map((g) => short(g.label, 28)), labels: { formatter: (v) => nf(v, 3) } },
  tooltip: { y: { formatter: (v) => `${nf(v, 4)} poin skor` } },
}))

function dirText(f) {
  if (f.direction === null || f.direction === undefined) return f.kind === 'category' ? 'Bergantung kategori' : '-'
  const hi = f.kind === 'tech' ? 'Adanya mesin' : f.kind === 'binary' ? 'Jawaban Ya' : 'Nilai tinggi'
  if (f.direction > 0.3) return `${hi} menaikkan skor`
  if (f.direction < -0.3) return `${hi} menurunkan skor`
  return 'Arah tidak konsisten'
}
const factorRows = computed(() => factors.filter((f) => grp.value === 'all' || f.group === grp.value).map((f) => ({
  key: f.key, rank: f.rank, label: f.label, group: f.group, importance: f.importance, share: f.share, std: f.std, dir: dirText(f), controllable: f.controllable,
})))
const factorCols = [
  { key: 'rank', label: 'Peringkat', align: 'right' },
  { key: 'label', label: 'Faktor' },
  { key: 'importance', label: 'Rata-rata |SHAP|', align: 'right', format: (v) => nf(v, 4) },
  { key: 'share', label: 'Kontribusi', align: 'right', format: (v) => pc(v) },
  { key: 'std', label: 'Simpangan', align: 'right', format: (v) => nf(v, 4) },
  { key: 'dir', label: 'Arah pengaruh' },
  { key: 'controllable', label: 'Status', sortable: false },
]

// Sebaran (beeswarm)
const SWARM_N = 15
const jitter = (i, j) => (((i * 9301 + j * 49297 + 7) % 233280) / 233280 - 0.5) * 0.62
function xnorm(f, j) {
  const col = shap.x.map((r) => r[j])
  if (f.kind === 'category') return col.map(() => null)
  if (f.kind === 'binary') return col.map((v) => (v === null ? null : v))
  if (f.kind === 'tech') return col.map((v) => (v === null ? null : v >= 0 ? 1 : 0))
  const vals = col.filter((v) => v !== null).sort((a, b) => a - b)
  if (!vals.length) return col.map(() => null)
  const lo = vals[Math.floor(vals.length * 0.05)]
  const hi = vals[Math.min(vals.length - 1, Math.floor(vals.length * 0.95))]
  return col.map((v) => (v === null ? null : hi > lo ? Math.min(1, Math.max(0, (v - lo) / (hi - lo))) : 0.5))
}
const swarm = computed(() => {
  const n = Math.min(SWARM_N, factors.length)
  const buckets = { low: [], mid: [], high: [], na: [] }
  for (let j = 0; j < n; j++) {
    const f = factors[j]
    const xn = xnorm(f, j)
    store.rmus.forEach((r, i) => {
      const nv = xn[i]
      const b = nv === null ? 'na' : nv < 0.34 ? 'low' : nv > 0.66 ? 'high' : 'mid'
      buckets[b].push({ x: Number(shap.values[i][j].toFixed(5)), y: Number((j + jitter(i, j)).toFixed(3)), id: r.id, label: f.label, val: formatFactorValue(f, shap.x[i][j]) })
    })
  }
  const defs = [['low', 'Nilai rendah', COLORS.blue], ['mid', 'Nilai sedang', COLORS.mid], ['high', 'Nilai tinggi', COLORS.coral], ['na', 'Kategorik atau tidak diketahui', COLORS.gray]]
  const used = defs.filter(([k]) => buckets[k].length)
  return {
    height: 90 + 30 * (n + 1),
    series: used.map(([k, name]) => ({ name, data: buckets[k] })),
    options: opts(90 + 30 * (n + 1), {
      chart: { type: 'scatter', zoom: { enabled: false }, animations: { enabled: false } },
      colors: used.map(([, , c]) => c),
      markers: { size: 3.5, strokeWidth: 0, fillOpacity: 0.75 },
      xaxis: { type: 'numeric', tickAmount: 8, title: { text: 'Nilai SHAP (poin skor efisiensi)' }, labels: { formatter: (v) => nf(v, 3) } },
      yaxis: { min: -1, max: n, tickAmount: n + 1, reversed: true, labels: { maxWidth: 260, formatter: (v) => { const k = Math.round(v); return Math.abs(v - k) < 1e-6 && k >= 0 && k < n ? short(factors[k].label, 40) : '' } } },
      annotations: { xaxis: [{ x: 0, borderColor: '#B4B2A9', strokeDashArray: 4 }] },
      tooltip: { custom: ({ seriesIndex, dataPointIndex, w }) => { const p = w.config.series[seriesIndex].data[dataPointIndex]; return `<div style="padding:8px 12px;font-size:12px"><div style="font-weight:600">${p.id}</div><div>${p.label}</div><div>Nilai: ${p.val}</div><div>SHAP: ${diff(p.x, 4)}</div></div>` } },
    }),
  }
})

// Dependensi
const depKey = ref(factors[0]?.key)
const depIdx = computed(() => factors.findIndex((f) => f.key === depKey.value))
const depF = computed(() => factors[depIdx.value])
const dep = computed(() => {
  const f = depF.value
  const j = depIdx.value
  const pts = store.rmus.map((r, i) => ({ id: r.id, code: shap.x[i][j], phi: shap.values[i][j], i }))
  const yAxis = { title: { text: 'Kontribusi SHAP (poin skor)' }, labels: { formatter: (v) => nf(v, 3) } }
  const zero = { yaxis: [{ y: 0, borderColor: '#B4B2A9', strokeDashArray: 4 }] }
  if (f.kind === 'category') {
    const acc = f.categories.map(() => ({ s: 0, n: 0 }))
    pts.forEach((p) => { if (p.code !== null) { const c = Math.round(p.code); acc[c].s += p.phi; acc[c].n += 1 } })
    return {
      type: 'bar', height: 320,
      series: [{ name: 'Rata-rata SHAP', data: acc.map((a) => (a.n ? Number((a.s / a.n).toFixed(5)) : 0)) }],
      options: opts(320, {
        chart: { type: 'bar' }, legend: { show: false },
        plotOptions: { bar: { columnWidth: '45%', borderRadius: 3, colors: { ranges: [{ from: -10, to: 0, color: COLORS.coral }, { from: 0, to: 10, color: COLORS.teal }] } } },
        xaxis: { categories: f.categories.map((c, i) => `${short(c, 22)} (${acc[i].n} RMU)`) }, yaxis: yAxis, annotations: zero,
        tooltip: { y: { formatter: (v) => `${diff(v, 4)} poin skor` } },
      }),
    }
  }
  const valid = pts.filter((p) => p.code !== null)
  const data = valid.map((p, k) => ({ x: Number((f.kind === 'binary' ? p.code + jitter(k, 3) * 0.3 : p.code).toFixed(4)), y: Number(p.phi.toFixed(5)), id: p.id, code: p.code }))
  const xs = valid.map((p) => p.code)
  const xmin = Math.min(...xs)
  const xmax = Math.max(...xs)
  let xaxis = { type: 'numeric', title: { text: f.label }, labels: { formatter: (v) => (f.fmt === 'frac' ? `${nf(v * 100)}%` : f.fmt === 'bulan' ? (BULAN[Math.round(v) - 1] ?? '').slice(0, 3) : nf(v, Math.abs(v) < 10 && f.fmt !== 'int' ? 1 : 0)) } }
  if (f.kind === 'binary') xaxis = { ...xaxis, min: -0.5, max: 1.5, tickAmount: 4, labels: { formatter: (v) => (v === 0 ? 'Tidak' : v === 1 ? 'Ya' : '') } }
  if (f.kind === 'tech') xaxis = { ...xaxis, min: -2, max: Math.max(xmax, 1) + 1, tickAmount: Math.max(xmax, 1) + 3, title: { text: `${f.label} (umur mesin, tahun)` }, labels: { formatter: (v) => (v === -1 ? 'Tidak ada' : Number.isInteger(v) && v >= 0 ? nf(v) : '') } }
  return {
    type: 'scatter', height: 340,
    series: [{ name: f.label, data }],
    options: opts(340, {
      chart: { type: 'scatter', zoom: { enabled: false }, animations: { enabled: false } },
      colors: [gcolor(f.group)], legend: { show: false }, markers: { size: 5, strokeWidth: 0, fillOpacity: 0.7 },
      xaxis, yaxis: yAxis, annotations: zero,
      tooltip: { custom: ({ seriesIndex, dataPointIndex, w }) => { const p = w.config.series[seriesIndex].data[dataPointIndex]; return `<div style="padding:8px 12px;font-size:12px"><div style="font-weight:600">${p.id}</div><div>Nilai: ${formatFactorValue(f, p.code)}</div><div>SHAP: ${diff(p.y, 4)}</div></div>` } },
    }),
  }
})

// Per RMU
const rmu = computed(() => store.selected)
const local = computed(() => {
  const i = store.selectedIndex
  return factors.map((f, j) => ({ f, j, phi: shap.values[i][j], code: shap.x[i][j] }))
})
const localTop = computed(() => [...local.value].sort((a, b) => Math.abs(b.phi) - Math.abs(a.phi)).slice(0, 12))
const localSeries = computed(() => [{ name: 'Kontribusi SHAP', data: localTop.value.map((l) => Number(l.phi.toFixed(5))) }])
const localOptions = computed(() => opts(400, {
  chart: { type: 'bar' }, legend: { show: false },
  plotOptions: { bar: { horizontal: true, borderRadius: 3, barHeight: '66%', colors: { ranges: [{ from: -10, to: 0, color: COLORS.coral }, { from: 0, to: 10, color: COLORS.teal }] } } },
  xaxis: { categories: localTop.value.map((l) => short(l.f.label, 40)), labels: { formatter: (v) => nf(v, 3) } },
  tooltip: { y: { formatter: (v) => `${diff(v, 4)} poin skor` } },
}))
</script>
