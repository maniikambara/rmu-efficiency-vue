<template>
  <div>
    <div class="mb-5">
      <h1 class="section-title text-xl">Model dan Validasi</h1>
      <p class="section-sub">
        Evaluasi model {{ store.modelLabel }} dengan validasi silang bersarang yang diulang {{ cv.repeats }} kali ({{ cv.outer_folds }} lipatan luar, {{ cv.inner_folds }} lipatan dalam
        untuk pencarian hiperparameter), pembanding model lain, dan uji permutasi.
      </p>
    </div>

    <div :class="['rounded-xl border p-4 mb-5 text-sm', VERDICT_META[store.verdict.grade]?.box]">
      <p><strong class="font-semibold">Status validitas model: {{ store.verdict.label }}.</strong> {{ store.verdict.text }}</p>
      <p class="text-xs mt-2 opacity-80">
        Kriteria: belum valid bila p uji permutasi di atas 0,05 atau R² validasi silang di bawah 0,05; lemah bila R² di bawah 0,30; cukup bila di bawah 0,60; baik bila 0,60 ke atas.
        Ambang ini adalah panduan praktis, bukan standar baku.
      </p>
    </div>

    <div v-if="model.advice" class="rounded-xl border border-amber-500/30 bg-amber-50 p-4 mb-5 text-sm text-gray-800">
      <strong class="font-semibold">Saran model.</strong> {{ model.advice }}
    </div>

    <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
      <StatCard label="R² validasi silang" :value="nf(xgb.r2, 3)" :sub="`antar pengulangan ± ${nf(xgb.r2_rep_std, 3)}, antar lipatan ${nf(xgb.r2_fold_mean, 3)} ± ${nf(xgb.r2_fold_std, 3)}`" />
      <StatCard label="RMSE" :value="nf(xgb.rmse, 4)" :sub="`pembanding rata-rata ${nf(base.rmse, 4)}`" />
      <StatCard label="Korelasi peringkat (Spearman)" :value="nf(xgb.spearman, 3)" sub="prediksi lawan skor DEA" />
      <StatCard label="p uji permutasi" :value="perm ? nf(perm.p_value, 3) : '-'" :sub="perm ? `${perm.n_perm} permutasi target` : 'dilewati'" />
    </div>

    <div class="grid lg:grid-cols-5 gap-4 mb-4">
      <div class="card lg:col-span-3">
        <h2 class="section-title">Perbandingan Model</h2>
        <p class="section-sub">Rata-rata dari {{ cv.repeats }} pengulangan; metrik tiap pengulangan dihitung dari prediksi data uji seluruh lipatan luar. R² negatif berarti lebih buruk daripada menebak rata-rata.</p>
        <div class="overflow-x-auto mb-3">
          <table class="data-table">
            <thead><tr><th>Model</th><th class="text-right">R²</th><th class="text-right">RMSE</th><th class="text-right">MAE</th><th class="text-right">Spearman</th><th class="text-right">R² antar lipatan</th></tr></thead>
            <tbody>
              <tr v-for="t in cv.table" :key="t.key" :class="t.selected ? 'bg-teal-50/50 font-medium' : ''">
                <td>{{ t.label }} <span v-if="t.selected" class="badge-eff ml-1">dipakai</span></td>
                <td class="text-right tabular-nums">{{ nf(t.r2, 3) }}</td>
                <td class="text-right tabular-nums">{{ nf(t.rmse, 4) }}</td>
                <td class="text-right tabular-nums">{{ nf(t.mae, 4) }}</td>
                <td class="text-right tabular-nums">{{ nf(t.spearman, 3) }}</td>
                <td class="text-right tabular-nums">{{ nf(t.r2_fold_mean, 3) }} ± {{ nf(t.r2_fold_std, 3) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <apexchart type="bar" :options="cmpOptions" :series="cmpSeries" height="220" />
      </div>
      <div class="card lg:col-span-2">
        <h2 class="section-title">Uji Permutasi</h2>
        <p class="section-sub">
          Distribusi R² validasi silang bila skor efisiensi diacak. Batang hijau menandai rentang R² model dengan hiperparameter tetap pada target asli ({{ perm ? nf(perm.observed, 3) : '-' }}).
        </p>
        <apexchart v-if="perm" type="bar" :options="permOptions" :series="permSeries" height="260" />
        <p v-else class="text-sm text-gray-400 py-8">Uji permutasi dilewati. Jalankan pipeline tanpa opsi <code>--permutations 0</code>.</p>
        <p v-if="perm" class="text-xs text-gray-500 mt-2">
          Nilai p adalah proporsi permutasi acak yang menyamai atau melampaui R² sebenarnya. Nilai p kecil menunjukkan pola yang ditangkap model bukan kebetulan.
          Uji ini memakai hiperparameter tetap agar adil bagi data asli dan data acak.
        </p>
      </div>
    </div>

    <div class="grid lg:grid-cols-2 gap-4 mb-4">
      <div class="card">
        <h2 class="section-title">Prediksi dan Skor Aktual</h2>
        <p class="section-sub">Prediksi out-of-fold dari model {{ store.modelLabel }}, dirata-ratakan antar pengulangan. Titik yang mengikuti garis putus-putus berarti prediksi akurat.</p>
        <apexchart type="line" :options="scatterOptions" :series="scatterSeries" height="320" />
      </div>
      <div class="card">
        <h2 class="section-title">Distribusi Galat</h2>
        <p class="section-sub">Skor aktual dikurangi prediksi out-of-fold. Rata-rata galat {{ nf(resMean, 4) }}.</p>
        <apexchart type="bar" :options="resOptions" :series="resSeries" height="320" />
      </div>
    </div>

    <div class="grid lg:grid-cols-2 gap-4 mb-4">
      <div class="card">
        <h2 class="section-title">Hiperparameter Model Akhir</h2>
        <p class="section-sub">
          {{ model.family === 'blend' ? 'Prediksi gabungan adalah 0,5 kali XGBoost ditambah 0,5 kali Elastic Net.' : '' }}
          XGBoost dipilih lewat pencarian acak {{ cv.search_iter }} kombinasi dengan validasi silang {{ cv.outer_folds }} lipatan pada seluruh data.
        </p>
        <table v-if="model.family !== 'enet'" class="data-table mb-3">
          <thead><tr><th colspan="2">XGBoost</th></tr></thead>
          <tbody>
            <tr v-for="(v, k) in model.params" :key="k"><td>{{ PARAM_LABEL[k] ?? k }}</td><td class="text-right tabular-nums">{{ nf(v, Number.isInteger(v) ? 0 : 3) }}</td></tr>
          </tbody>
        </table>
        <table v-if="model.enet" class="data-table mb-3">
          <thead><tr><th colspan="2">Elastic Net (dipilih lewat validasi silang internal)</th></tr></thead>
          <tbody>
            <tr><td>Kekuatan regularisasi (alpha)</td><td class="text-right tabular-nums">{{ nf(model.enet.alpha, 4) }}</td></tr>
            <tr><td>Rasio L1 (l1_ratio)</td><td class="text-right tabular-nums">{{ nf(model.enet.l1_ratio, 2) }}</td></tr>
          </tbody>
        </table>
        <p class="text-xs text-gray-500">
          R² pada data latih {{ nf(model.train.r2, 3) }} berbanding R² validasi silang {{ nf(xgb.r2, 3) }}. Selisih besar menandakan model menghafal data latih.
          Fitur: {{ model.n_features }} kolom dari {{ model.n_factors }} faktor, untuk {{ model.n }} RMU.
        </p>
      </div>
      <div class="card">
        <h2 class="section-title">Hasil per Lipatan</h2>
        <p class="section-sub">Kinerja model yang dipakai pada tiap lipatan uji beserta hiperparameter XGBoost terpilih.</p>
        <div class="overflow-auto max-h-80">
          <table class="data-table">
            <thead><tr><th>Ulangan</th><th>Lipatan</th><th class="text-right">Uji</th><th class="text-right">R²</th><th class="text-right">RMSE</th><th class="text-right">Pohon</th><th class="text-right">Kedalaman</th></tr></thead>
            <tbody>
              <tr v-for="f in cv.folds" :key="`${f.rep}-${f.fold}`">
                <td>{{ f.rep }}</td>
                <td>{{ f.fold }}</td>
                <td class="text-right tabular-nums">{{ f.n_test }}</td>
                <td class="text-right tabular-nums">{{ nf(f.metrics[model.family].r2, 3) }}</td>
                <td class="text-right tabular-nums">{{ nf(f.metrics[model.family].rmse, 4) }}</td>
                <td class="text-right tabular-nums">{{ f.params.n_estimators }}</td>
                <td class="text-right tabular-nums">{{ f.params.max_depth }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <div class="grid lg:grid-cols-2 gap-4">
      <div class="card">
        <h2 class="section-title">Sensitivitas Spesifikasi DEA</h2>
        <p class="section-sub">Peringkat RMU diuji terhadap spesifikasi DEA lain. Korelasi tinggi berarti peringkat tidak bergantung pada pilihan model.</p>
        <div class="overflow-x-auto">
          <table class="data-table">
            <thead><tr><th>Spesifikasi</th><th class="text-right">Efisien</th><th class="text-right">Rata-rata</th><th class="text-right">Terendah</th><th class="text-right">Spearman</th></tr></thead>
            <tbody>
              <tr v-for="s in dea.sensitivity" :key="s.rts + s.orientation" :class="s.main ? 'bg-teal-50/50 font-medium' : ''">
                <td>{{ s.rts.toUpperCase() }}, orientasi {{ s.orientation }} <span v-if="s.main" class="badge-eff ml-1">utama</span></td>
                <td class="text-right tabular-nums">{{ s.n_efficient }}</td>
                <td class="text-right tabular-nums">{{ nf(s.mean, 3) }}</td>
                <td class="text-right tabular-nums">{{ nf(s.min, 3) }}</td>
                <td class="text-right tabular-nums">{{ nf(s.spearman, 3) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <div class="card">
        <h2 class="section-title">Pemeriksaan Internal Pipeline</h2>
        <p class="section-sub">Dijalankan otomatis setiap kali data dibangun ulang.</p>
        <ul class="space-y-2 text-sm">
          <li v-for="c in store.meta.checks" :key="c.name" class="flex items-start gap-2">
            <span :class="c.ok ? 'badge-eff' : 'badge-tidak'">{{ c.ok ? 'Lolos' : 'Gagal' }}</span>
            <span>{{ c.name }}<span v-if="c.detail" class="text-gray-400">: {{ c.detail }}</span></span>
          </li>
        </ul>
        <p class="text-xs text-gray-400 mt-4">
          Dibuat {{ new Date(store.meta.generated_at).toLocaleString('id-ID') }} dalam {{ nf(store.meta.runtime_seconds) }} detik.
          Python {{ store.meta.versions.python }}, xgboost {{ store.meta.versions.xgboost }}, scikit-learn {{ store.meta.versions.sklearn }}, seed {{ store.meta.seed }}.
        </p>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import StatCard from '@/components/StatCard.vue'
import { useDataStore, VERDICT_META } from '@/stores/dataStore'
import { nf, histogram } from '@/utils/format'
import { opts, COLORS } from '@/utils/chartConfig'

const store = useDataStore()
const model = store.raw.model
const cv = model.cv
const perm = model.permutation
const dea = store.raw.dea
const xgb = store.cvMain
const base = cv.table.find((t) => t.key === 'rata_rata')

const PARAM_LABEL = {
  n_estimators: 'Jumlah pohon', learning_rate: 'Laju pembelajaran', max_depth: 'Kedalaman maksimum', min_child_weight: 'Bobot minimum daun',
  subsample: 'Subsampel baris', colsample_bytree: 'Subsampel kolom', reg_lambda: 'Regularisasi L2 (lambda)', reg_alpha: 'Regularisasi L1 (alpha)', gamma: 'Gamma',
}

// Perbandingan model
const cmpSeries = computed(() => [{ name: 'R² validasi silang', data: cv.table.map((t) => Number((t.r2 ?? 0).toFixed(4))) }])
const cmpOptions = computed(() => opts(220, {
  chart: { type: 'bar' }, legend: { show: false },
  plotOptions: { bar: { columnWidth: '45%', borderRadius: 3, distributed: true } },
  colors: cv.table.map((t) => (t.selected ? COLORS.teal : COLORS.mid)),
  xaxis: { categories: cv.table.map((t) => (t.key === 'blend' ? 'Gabungan' : t.label)) },
  yaxis: { title: { text: 'R²' }, labels: { formatter: (v) => nf(v, 2) } },
  annotations: { yaxis: [{ y: 0, borderColor: '#888780', strokeDashArray: 0 }] },
  tooltip: { y: { formatter: (v) => nf(v, 3) } },
}))

// Prediksi lawan aktual (garis y = x sebagai seri garis pada grafik gabungan)
const scatterSeries = computed(() => {
  const pts = store.rmus.map((r) => ({ x: Number(r.dea.score.toFixed(4)), y: Number(r.oof.toFixed(4)), id: r.id }))
  const lo = Math.min(...pts.map((p) => Math.min(p.x, p.y)))
  return [
    { name: 'RMU', type: 'scatter', data: pts },
    { name: 'Prediksi sempurna', type: 'line', data: [{ x: Number((Math.floor(lo * 20) / 20).toFixed(2)), y: Number((Math.floor(lo * 20) / 20).toFixed(2)) }, { x: 1, y: 1 }] },
  ]
})
const scatterOptions = computed(() => opts(320, {
  chart: { type: 'line', zoom: { enabled: false }, animations: { enabled: false } },
  colors: [COLORS.blue, COLORS.gray],
  stroke: { width: [0, 2], dashArray: [0, 5], curve: 'straight' },
  markers: { size: [4, 0], strokeWidth: 0, fillOpacity: 0.65 },
  xaxis: { type: 'numeric', title: { text: 'Skor DEA aktual' }, labels: { formatter: (v) => nf(v, 2) }, tickAmount: 6 },
  yaxis: { title: { text: 'Prediksi out-of-fold' }, labels: { formatter: (v) => nf(v, 2) }, tickAmount: 6 },
  tooltip: { shared: false, intersect: true, x: { show: false }, y: { formatter: (v) => nf(v, 3) } },
}))

// Galat
const residuals = computed(() => store.rmus.map((r) => r.dea.score - r.oof))
const resMean = computed(() => residuals.value.reduce((s, v) => s + v, 0) / residuals.value.length)
const resHist = computed(() => histogram(residuals.value, 0.02, Math.min(...residuals.value), Math.max(...residuals.value)))
const resSeries = computed(() => [{ name: 'Jumlah RMU', data: resHist.value.counts }])
const resOptions = computed(() => opts(320, {
  chart: { type: 'bar' }, legend: { show: false },
  plotOptions: { bar: { columnWidth: '90%', borderRadius: 2 } },
  colors: [COLORS.blue],
  xaxis: { categories: resHist.value.labels, tickAmount: 10, title: { text: 'Galat (skor aktual dikurangi prediksi)' }, labels: { rotate: -45, rotateAlways: true, style: { fontSize: '10px' }, hideOverlappingLabels: true } },
  yaxis: { title: { text: 'Jumlah RMU' }, labels: { formatter: (v) => nf(v) } },
}))

// Permutasi
const permHist = computed(() => {
  if (!perm) return null
  const all = [...perm.null, perm.observed]
  return histogram(perm.null, 0.02, Math.min(...all), Math.max(...all) + 1e-9)
})
const obsBin = computed(() => (permHist.value ? Math.min(permHist.value.counts.length - 1, Math.max(0, Math.floor((perm.observed - permHist.value.start) / 0.02 + 1e-9))) : -1))
const permSeries = computed(() => (permHist.value ? [
  { name: 'Permutasi acak', data: permHist.value.counts },
  { name: 'Model pada target asli', data: permHist.value.counts.map((_, i) => (i === obsBin.value ? 1 : 0)) },
] : []))
const permOptions = computed(() => {
  const h = permHist.value
  return opts(260, {
    chart: { type: 'bar', stacked: true },
    plotOptions: { bar: { columnWidth: '90%', borderRadius: 2 } },
    colors: [COLORS.mid, COLORS.teal],
    xaxis: { categories: h?.labels ?? [], tickAmount: 8, title: { text: 'R² validasi silang' }, labels: { rotate: -45, rotateAlways: true, style: { fontSize: '10px' }, hideOverlappingLabels: true } },
    yaxis: { title: { text: 'Jumlah permutasi' }, labels: { formatter: (v) => nf(v) } },
  })
})
</script>
