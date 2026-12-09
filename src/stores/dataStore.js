import { defineStore } from 'pinia'
import { ref, computed } from 'vue'

export const CLASS_KEYS = ['efisien', 'cukup', 'kurang', 'tidak']

export const CLASS_META = {
  efisien: { label: 'Efisien', color: '#1D9E75', badge: 'badge-eff' },
  cukup: { label: 'Cukup efisien', color: '#378ADD', badge: 'badge-cukup' },
  kurang: { label: 'Kurang efisien', color: '#BA7517', badge: 'badge-kurang' },
  tidak: { label: 'Tidak efisien', color: '#D85A30', badge: 'badge-tidak' },
}

export const VERDICT_META = {
  baik: { color: '#1D9E75', box: 'bg-teal-50 border-teal-100 text-teal-900', badge: 'badge-eff' },
  cukup: { color: '#378ADD', box: 'bg-blue-50 border-blue-100 text-gray-800', badge: 'badge-cukup' },
  lemah: { color: '#BA7517', box: 'bg-amber-50 border-amber-100 text-gray-800', badge: 'badge-kurang' },
  tidak_valid: { color: '#D85A30', box: 'bg-red-50 border-red-100 text-gray-800', badge: 'badge-tidak' },
}

export const ROLE_META = {
  id: { label: 'ID RMU', badge: 'badge-neutral' },
  dea_input: { label: 'Input DEA', badge: 'badge-eff' },
  dea_output: { label: 'Output DEA', badge: 'badge-cukup' },
  fitur: { label: 'Fitur model', badge: 'badge-kurang' },
  dikecualikan: { label: 'Dikecualikan', badge: 'badge-neutral' },
}

export const RTS_LABEL = { CRS: 'Skala optimal', IRS: 'Skala terlalu kecil', DRS: 'Skala terlalu besar' }
export const COST_LABEL = { 1: 'Rendah', 2: 'Sedang', 3: 'Tinggi' }

function readStored() {
  try {
    return localStorage.getItem('rmu_selected') || ''
  } catch {
    return ''
  }
}

export const useDataStore = defineStore('data', () => {
  const raw = ref(null)
  const loading = ref(false)
  const error = ref(null)
  const selectedId = ref(readStored())

  async function loadData() {
    if (raw.value) return
    loading.value = true
    error.value = null
    try {
      const res = await fetch(`${import.meta.env.BASE_URL}data.json`)
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      raw.value = await res.json()
      if (!raw.value.rmus.some((r) => r.id === selectedId.value)) {
        const worst = [...raw.value.rmus].sort((a, b) => b.dea.rank - a.dea.rank)[0]
        selectedId.value = worst?.id || ''
      }
    } catch (e) {
      error.value = e.message
    } finally {
      loading.value = false
    }
  }

  function select(id) {
    selectedId.value = id
    try {
      localStorage.setItem('rmu_selected', id)
    } catch {
      /* penyimpanan lokal tidak tersedia */
    }
  }

  const meta = computed(() => raw.value?.meta ?? {})
  const rmus = computed(() => raw.value?.rmus ?? [])
  const index = computed(() => new Map(rmus.value.map((r, i) => [r.id, i])))
  const byId = computed(() => new Map(rmus.value.map((r) => [r.id, r])))
  const selected = computed(() => byId.value.get(selectedId.value) ?? rmus.value[0] ?? null)
  const selectedIndex = computed(() => (selected.value ? index.value.get(selected.value.id) : -1))
  const ranked = computed(() => [...rmus.value].sort((a, b) => a.dea.rank - b.dea.rank))
  const groups = computed(() => raw.value?.groups ?? [])
  const groupMap = computed(() => Object.fromEntries(groups.value.map((g) => [g.key, g])))
  const shap = computed(() => raw.value?.shap ?? null)
  const factors = computed(() => raw.value?.shap?.factors ?? [])
  const factorByKey = computed(() => Object.fromEntries(factors.value.map((f, i) => [f.key, { ...f, col: i }])))
  const verdict = computed(() => raw.value?.model?.verdict ?? { grade: 'tidak_valid', label: '-', text: '' })
  const reliable = computed(() => ['cukup', 'baik'].includes(verdict.value.grade))
  const cvMain = computed(() => raw.value?.model?.cv?.table?.find((t) => t.selected) ?? null)
  const modelLabel = computed(() => raw.value?.model?.family_label ?? 'Model')

  return { raw, loading, error, selectedId, loadData, select, meta, rmus, index, byId, selected, selectedIndex, ranked, groups, groupMap, shap, factors, factorByKey, verdict, reliable, cvMain, modelLabel }
})
