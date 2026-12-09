<template>
  <div>
    <div class="mb-5">
      <h1 class="section-title text-xl">Rekomendasi Kombinasi Parameter (Genetic Algorithm)</h1>
      <p class="section-sub">
        GA mencari kombinasi faktor yang dapat diubah dengan prediksi efisiensi tertinggi menurut model {{ store.modelLabel }}.
        Faktor konteks (misalnya umur RMU dan luas lahan) tidak diubah.
      </p>
    </div>

    <ValidityBanner />

    <div v-if="gated && !showAnyway" class="card text-center py-10">
      <h2 class="section-title">Rekomendasi ditahan</h2>
      <p class="section-sub max-w-xl mx-auto">
        Model belum lolos validasi, sehingga rekomendasi GA yang dihasilkannya sebagian besar mencerminkan pola kebetulan pada data dan tidak ditampilkan secara bawaan.
        Perbaiki data atau tambah jumlah RMU, lalu jalankan ulang pipeline.
      </p>
      <div class="flex flex-wrap justify-center gap-2">
        <router-link to="/validation" class="btn-secondary">Lihat validasi model</router-link>
        <button class="btn-primary" @click="showAnyway = true">Tampilkan sebagai ilustrasi</button>
      </div>
    </div>
    <p v-else-if="gated" class="text-xs text-amber-700 mb-3">Ilustrasi: hasil di bawah berasal dari model yang belum valid dan tidak boleh dijadikan dasar keputusan.</p>

    <div v-if="visible" class="flex flex-wrap gap-1.5 mb-4">
      <button v-for="t in tabs" :key="t.id" @click="tab = t.id" :class="['tab-btn', tab === t.id ? 'tab-active' : 'tab-inactive']">{{ t.label }}</button>
    </div>

    <!-- Global -->
    <div v-if="visible && tab === 'global'">
      <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
        <StatCard label="Prediksi RMU prototipe" :value="nf(gl.base_pred, 3)" sub="median dan modus seluruh RMU" />
        <StatCard label="Prediksi kombinasi optimal" :value="nf(gl.best_pred, 3)" :sub="`${nf(gl.evals)} evaluasi model`" />
        <StatCard label="Kenaikan prediksi" :value="diff(gl.delta)" :sub="`poin skor, galat baku bootstrap ${nf(gl.delta_se, 3)}`" />
        <StatCard label="Faktor yang diubah" :value="`${gl.n_changes} dari ${ga.genes.length}`" sub="faktor yang dapat diubah" />
      </div>

      <div class="card mb-4">
        <h2 class="section-title">Profil Optimal</h2>
        <p class="section-sub">
          Kondisi RMU prototipe dibandingkan kombinasi optimal. Kolom RMU sudah setara menunjukkan porsi RMU yang sudah berada pada kondisi rekomendasi atau melampauinya.
        </p>
        <DataTable :columns="globalCols" :rows="globalRows" row-key="key" :page-size="12">
          <template #cell-label="{ row }">
            <span class="inline-flex items-center gap-2"><span class="w-2 h-2 rounded-full flex-shrink-0" :style="{ background: store.groupMap[row.group]?.color }"></span>{{ row.label }}</span>
          </template>
          <template #cell-changed="{ row }"><span :class="row.changed ? 'badge-eff' : 'badge-neutral'">{{ row.changed ? 'Ubah' : 'Pertahankan' }}</span></template>
        </DataTable>
      </div>

      <div class="grid lg:grid-cols-5 gap-4">
        <div class="card lg:col-span-3">
          <h2 class="section-title">Konvergensi GA</h2>
          <p class="section-sub">Prediksi efisiensi terbaik dan rata-rata populasi pada tiap generasi.</p>
          <apexchart type="line" :options="convOptions" :series="convSeries" height="280" />
        </div>
        <div class="card lg:col-span-2 text-sm text-gray-600 space-y-2">
          <h2 class="section-title">Cara Membaca</h2>
          <p>RMU prototipe memakai median untuk faktor numerik dan modus untuk faktor biner dan kategorik dari seluruh RMU. Faktor konteks tetap pada nilai prototipe.</p>
          <p>Fitness GA adalah prediksi efisiensi (maksimum 1) dikurangi penalti {{ nf(ga.params.change_penalty, 3) }} per satuan biaya perubahan. Perubahan dipangkas bila kenaikannya, dikurangi {{ nf(ga.params.kappa, 1) }} kali galat baku dari {{ ga.params.boot }} model bootstrap, tidak melampaui penalti itu.</p>
          <p>Nilai numerik dibatasi pada persentil {{ ga.params.bound_lo }} sampai {{ ga.params.bound_hi }} data agar model tidak diminta memprediksi di luar pengalamannya.</p>
          <p>Populasi {{ ga.params.global_pop }}, hingga {{ ga.params.global_generations }} generasi, berhenti dini bila tidak membaik.</p>
        </div>
      </div>
    </div>

    <!-- Per RMU -->
    <div v-if="visible && tab === 'rmu'">
      <div class="card mb-4">
        <div class="grid sm:grid-cols-3 gap-3 items-end">
          <RmuSelect :model-value="store.selectedId" @update:model-value="store.select" />
          <p class="sm:col-span-2 text-xs text-gray-500">
            Maksimum {{ ga.params.max_changes }} perubahan per RMU. Mesin berumur kurang dari {{ ga.params.renew_min_age }} tahun tidak disarankan diganti.
            Nilai numerik hanya digeser hingga {{ pc(ga.params.max_step, 0) }} dari rentang data.
            Perubahan dipertahankan bila kenaikannya dikurangi {{ nf(ga.params.kappa, 1) }} kali galat baku dari {{ ga.params.boot }} model bootstrap masih melampaui penalti biaya.
          </p>
        </div>
      </div>

      <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
        <StatCard label="Skor DEA aktual" :value="nf(rmu.dea.score, 3)" :sub="`peringkat ${rmu.dea.rank}`" />
        <StatCard label="Prediksi model saat ini" :value="nf(rmu.ga.base, 3)" sub="sebelum perubahan" />
        <StatCard label="Prediksi setelah rekomendasi" :value="nf(rmu.ga.best, 3)" :sub="`${diff(rmu.ga.delta)} poin, galat baku ${nf(rmu.ga.delta_se, 3)}`" />
        <StatCard label="Estimasi skor baru" :value="nf(rmu.ga.est, 3)" sub="skor aktual ditambah selisih prediksi, maksimum 1" />
      </div>

      <div class="grid lg:grid-cols-5 gap-4 mb-4">
        <div class="card lg:col-span-3">
          <h2 class="section-title">Perubahan yang Disarankan untuk {{ rmu.id }}</h2>
          <p v-if="!rmu.ga.changes.length" class="text-sm text-gray-500 py-6">
            Tidak ada perubahan yang memberi manfaat bersih menurut model untuk RMU ini. Setiap perubahan dikenai penalti biaya, dan tidak ada yang menaikkan prediksi cukup besar.
          </p>
          <div v-else class="overflow-x-auto">
            <table class="data-table">
              <thead>
                <tr><th>Faktor</th><th>Saat ini</th><th>Disarankan</th><th class="text-right">Kenaikan</th><th>Biaya</th><th class="text-right">SHAP kini</th></tr>
              </thead>
              <tbody>
                <tr v-for="c in rmu.ga.changes" :key="c.key">
                  <td>
                    <span class="inline-flex items-start gap-2"><span class="w-2 h-2 mt-1.5 rounded-full flex-shrink-0" :style="{ background: store.groupMap[c.group]?.color }"></span>
                      <span>{{ c.label }}<span v-if="c.rank" class="block text-xs text-gray-400">peringkat SHAP {{ c.rank }}</span></span>
                    </span>
                  </td>
                  <td class="whitespace-nowrap text-gray-500">{{ c.from }}</td>
                  <td class="whitespace-nowrap font-medium text-teal-700">{{ c.to }}</td>
                  <td class="text-right tabular-nums">{{ diff(c.gain, 4) }}<span v-if="c.se !== null && c.se !== undefined" class="block text-xs text-gray-400">± {{ nf(c.se, 4) }}</span></td>
                  <td>{{ COST_LABEL[c.cost] }}</td>
                  <td :class="['text-right tabular-nums', (c.shap ?? 0) >= 0 ? 'text-teal-700' : 'text-red-700']">{{ c.shap === null ? '-' : diff(c.shap, 4) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p class="text-xs text-gray-400 mt-3">
            Kenaikan adalah selisih prediksi saat perubahan itu dicabut dari kombinasi; angka di bawahnya adalah galat baku antar model bootstrap. SHAP kini negatif berarti kondisi RMU pada faktor tersebut sedang menurunkan prediksi.
          </p>
        </div>
        <div class="card lg:col-span-2">
          <h2 class="section-title">Kontribusi Tiap Perubahan</h2>
          <p class="section-sub">Kenaikan prediksi yang dapat dikaitkan dengan masing-masing perubahan.</p>
          <apexchart v-if="rmu.ga.changes.length" type="bar" :options="gainOptions" :series="gainSeries" :height="Math.max(180, rmu.ga.changes.length * 54 + 60)" />
          <p v-else class="text-sm text-gray-400 py-6">Tidak ada perubahan.</p>
        </div>
      </div>

      <div class="card">
        <div class="flex flex-wrap items-end justify-between gap-3 mb-3">
          <div>
            <h2 class="section-title mb-0">Rekomendasi Seluruh RMU</h2>
            <p class="text-xs text-gray-400">Klik baris untuk membuka rincian di atas.</p>
          </div>
          <button class="btn-secondary" @click="exportCsv">Unduh CSV rekomendasi</button>
        </div>
        <DataTable :columns="allCols" :rows="allRows" :selected="store.selectedId" :default-sort="{ key: 'delta', dir: 'desc' }" @select="(r) => store.select(r.id)" />
      </div>
    </div>

    <!-- Prioritas -->
    <div v-if="visible && tab === 'priority'">
      <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-4">
        <StatCard label="RMU dengan rekomendasi" :value="nf(ga.summary.n_with_changes)" :sub="`dari ${nf(store.rmus.length)} RMU`" />
        <StatCard label="Rata-rata perubahan" :value="nf(ga.summary.mean_changes, 2)" sub="faktor per RMU" />
        <StatCard label="Rata-rata kenaikan" :value="diff(ga.summary.mean_delta)" :sub="`median ${diff(ga.summary.median_delta)}`" />
        <StatCard label="Kenaikan terbesar" :value="diff(ga.summary.max_delta)" sub="pada satu RMU" />
      </div>
      <div class="grid lg:grid-cols-5 gap-4">
        <div class="card lg:col-span-2">
          <h2 class="section-title">Faktor dengan Total Kenaikan Terbesar</h2>
          <p class="section-sub">Total kenaikan prediksi dari seluruh RMU, 10 faktor teratas.</p>
          <apexchart type="bar" :options="prioOptions" :series="prioSeries" height="340" />
        </div>
        <div class="card lg:col-span-3">
          <h2 class="section-title">Prioritas Intervensi</h2>
          <p class="section-sub">Gabungan hasil SHAP (peringkat pengaruh) dan GA (frekuensi dan besar kenaikan).</p>
          <DataTable :columns="prioCols" :rows="prioRows" row-key="key" :page-size="12" :default-sort="{ key: 'total_gain', dir: 'desc' }">
            <template #cell-label="{ row }">
              <span class="inline-flex items-center gap-2"><span class="w-2 h-2 rounded-full flex-shrink-0" :style="{ background: store.groupMap[row.group]?.color }"></span>{{ row.label }}</span>
            </template>
          </DataTable>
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
import { useDataStore, COST_LABEL } from '@/stores/dataStore'
import { nf, pc, short, downloadCsv } from '@/utils/format'
import { opts, COLORS } from '@/utils/chartConfig'

const store = useDataStore()
const ga = store.raw.ga
const gl = ga.global
const tab = ref('global')
const gated = computed(() => store.verdict.grade === 'tidak_valid')
const showAnyway = ref(false)
const visible = computed(() => !gated.value || showAnyway.value)
const tabs = [
  { id: 'global', label: 'Kombinasi Optimal Global' },
  { id: 'rmu', label: 'Per RMU' },
  { id: 'priority', label: 'Prioritas Intervensi' },
]
const diff = (v, d = 3) => (v === null || v === undefined ? '-' : `${v >= 0 ? '+' : '-'}${nf(Math.abs(v), d)}`)
const gcolor = (key) => store.groupMap[key]?.color ?? COLORS.gray

// Global
const globalRows = computed(() => gl.profile.map((p) => ({ ...p, rankv: p.rank ?? 999 })))
const globalCols = [
  { key: 'label', label: 'Faktor', cellClass: 'min-w-[12rem]' },
  { key: 'from', label: 'RMU prototipe' },
  { key: 'to', label: 'Rekomendasi', cellClass: 'font-medium text-teal-700 whitespace-nowrap' },
  { key: 'changed', label: 'Tindakan', sortable: false },
  { key: 'gain', label: 'Kenaikan', align: 'right', format: (v, row) => (v === null || v === undefined ? '-' : `${diff(v, 4)}${row.se != null ? ` ± ${nf(row.se, 4)}` : ''}`) },
  { key: 'share_now', label: 'RMU sudah setara', align: 'right', format: (v) => (v === null || v === undefined ? '-' : pc(v, 0)) },
  { key: 'rank', label: 'Peringkat SHAP', align: 'right' },
]
const convSeries = computed(() => [
  { name: 'Terbaik', data: gl.history.best.map((v, i) => ({ x: i + 1, y: v })) },
  { name: 'Rata-rata populasi', data: gl.history.mean.map((v, i) => ({ x: i + 1, y: v })) },
])
const convOptions = computed(() => opts(280, {
  chart: { type: 'line' }, colors: [COLORS.teal, COLORS.mid],
  stroke: { width: [3, 2], curve: 'straight' },
  xaxis: { type: 'numeric', title: { text: 'Generasi' }, labels: { formatter: (v) => nf(v) }, tickAmount: 6 },
  yaxis: { title: { text: 'Prediksi efisiensi' }, labels: { formatter: (v) => nf(v, 3) } },
  tooltip: { x: { formatter: (v) => `Generasi ${nf(v)}` }, y: { formatter: (v) => nf(v, 4) } },
}))

// Per RMU
const rmu = computed(() => store.selected)
const gainSeries = computed(() => [{ name: 'Kenaikan prediksi', data: rmu.value.ga.changes.map((c) => Number(c.gain.toFixed(5))) }])
const gainOptions = computed(() => opts(240, {
  chart: { type: 'bar' }, legend: { show: false },
  plotOptions: { bar: { horizontal: true, borderRadius: 3, barHeight: '60%', distributed: true } },
  colors: rmu.value.ga.changes.map((c) => gcolor(c.group)),
  xaxis: { categories: rmu.value.ga.changes.map((c) => short(c.label, 30)), labels: { formatter: (v) => nf(v, 3) } },
  tooltip: { y: { formatter: (v) => `${diff(v, 4)} poin skor` } },
}))
const allRows = computed(() => store.rmus.map((r) => ({ id: r.id, rank: r.dea.rank, score: r.dea.score, n: r.ga.changes.length, delta: r.ga.delta, est: r.ga.est })))
const allCols = [
  { key: 'id', label: 'ID RMU' },
  { key: 'rank', label: 'Peringkat DEA', align: 'right' },
  { key: 'score', label: 'Skor DEA', align: 'right', format: (v) => nf(v, 3) },
  { key: 'n', label: 'Jumlah perubahan', align: 'right' },
  { key: 'delta', label: 'Kenaikan prediksi', align: 'right', format: (v) => diff(v, 4) },
  { key: 'est', label: 'Estimasi skor baru', align: 'right', format: (v) => nf(v, 3) },
]
function exportCsv() {
  const flat = []
  for (const r of store.rmus) {
    if (!r.ga.changes.length) flat.push({ id: r.id, rank: r.dea.rank, factor: '', from: '', to: '', gain: '', se: '', cost: '' })
    for (const c of r.ga.changes) flat.push({ id: r.id, rank: r.dea.rank, factor: c.label, from: c.from, to: c.to, gain: c.gain, se: c.se ?? '', cost: COST_LABEL[c.cost] })
  }
  downloadCsv('rekomendasi_ga_rmu.csv', [
    { label: 'ID_RMU', key: 'id' }, { label: 'Peringkat_DEA', key: 'rank' }, { label: 'Faktor', key: 'factor' },
    { label: 'Saat_ini', key: 'from' }, { label: 'Disarankan', key: 'to' }, { label: 'Kenaikan_prediksi', key: 'gain' }, { label: 'Galat_baku_bootstrap', key: 'se' }, { label: 'Biaya', key: 'cost' },
  ], flat)
}

// Prioritas
const prioRows = computed(() => ga.priority.map((p) => ({ ...p })))
const prioCols = [
  { key: 'label', label: 'Faktor', cellClass: 'min-w-[12rem]' },
  { key: 'n_rmu', label: 'Jumlah RMU', align: 'right' },
  { key: 'pct_rmu', label: 'Persentase', align: 'right', format: (v) => pc(v, 0) },
  { key: 'mean_gain', label: 'Rata-rata kenaikan', align: 'right', format: (v) => diff(v, 4) },
  { key: 'total_gain', label: 'Total kenaikan', align: 'right', format: (v) => nf(v, 3) },
  { key: 'rank', label: 'Peringkat SHAP', align: 'right' },
]
const prioTop = computed(() => ga.priority.filter((p) => p.total_gain > 0).slice(0, 10))
const prioSeries = computed(() => [{ name: 'Total kenaikan', data: prioTop.value.map((p) => Number(p.total_gain.toFixed(4))) }])
const prioOptions = computed(() => opts(340, {
  chart: { type: 'bar' }, legend: { show: false },
  plotOptions: { bar: { horizontal: true, borderRadius: 3, barHeight: '62%', distributed: true } },
  colors: prioTop.value.map((p) => gcolor(p.group)),
  xaxis: { categories: prioTop.value.map((p) => short(p.label, 30)), labels: { formatter: (v) => nf(v, 2) } },
  tooltip: { y: { formatter: (v) => `${nf(v, 3)} poin skor dari seluruh RMU` } },
}))
</script>
