<template>
  <div>
    <div class="overflow-x-auto">
      <table class="data-table">
        <thead>
          <tr class="border-b border-gray-100">
            <th
              v-for="c in columns" :key="c.key"
              :class="[c.align === 'right' ? 'text-right' : '', c.sortable === false ? '' : 'cursor-pointer hover:text-gray-600']"
              @click="c.sortable === false ? null : toggle(c)"
            >
              <span class="inline-flex items-center gap-1">
                {{ c.label }}
                <svg v-if="sortKey === c.key" :class="['w-3 h-3', sortDir === 'desc' ? 'rotate-180' : '']" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="18 15 12 9 6 15" /></svg>
              </span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in pageRows" :key="row[rowKey]"
            :class="[selected !== undefined && selected === row[rowKey] ? 'bg-teal-50' : '', clickable ? 'cursor-pointer' : '']"
            @click="$emit('select', row)"
          >
            <td v-for="c in columns" :key="c.key" :class="[c.align === 'right' ? 'text-right tabular-nums' : '', c.cellClass || '']">
              <slot :name="`cell-${c.key}`" :row="row" :value="row[c.key]">{{ display(c, row) }}</slot>
            </td>
          </tr>
          <tr v-if="!pageRows.length">
            <td :colspan="columns.length" class="text-center text-gray-400 py-8">{{ empty }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="totalPages > 1" class="flex items-center justify-between mt-3 text-xs text-gray-500">
      <span>Menampilkan {{ from }} sampai {{ to }} dari {{ sorted.length }}</span>
      <div class="flex items-center gap-2">
        <button class="btn-secondary px-3 py-1 text-xs" :disabled="page === 1" @click="page--">Sebelumnya</button>
        <span>Halaman {{ page }} dari {{ totalPages }}</span>
        <button class="btn-secondary px-3 py-1 text-xs" :disabled="page === totalPages" @click="page++">Berikutnya</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, getCurrentInstance } from 'vue'

const props = defineProps({
  columns: { type: Array, required: true },
  rows: { type: Array, required: true },
  rowKey: { type: String, default: 'id' },
  pageSize: { type: Number, default: 15 },
  selected: { type: String, default: undefined },
  defaultSort: { type: Object, default: null },
  empty: { type: String, default: 'Tidak ada data yang sesuai.' },
})
defineEmits(['select'])

const clickable = !!getCurrentInstance().vnode.props?.onSelect
const sortKey = ref(props.defaultSort?.key ?? null)
const sortDir = ref(props.defaultSort?.dir ?? 'asc')
const page = ref(1)

function toggle(c) {
  if (sortKey.value === c.key) sortDir.value = sortDir.value === 'asc' ? 'desc' : 'asc'
  else {
    sortKey.value = c.key
    sortDir.value = c.align === 'right' ? 'desc' : 'asc'
  }
}

const sorted = computed(() => {
  if (!sortKey.value) return props.rows
  const k = sortKey.value
  const dir = sortDir.value === 'asc' ? 1 : -1
  return [...props.rows].sort((a, b) => {
    const x = a[k]
    const y = b[k]
    if (x === null || x === undefined) return 1
    if (y === null || y === undefined) return -1
    if (typeof x === 'number' && typeof y === 'number') return (x - y) * dir
    return String(x).localeCompare(String(y), 'id', { numeric: true }) * dir
  })
})

const totalPages = computed(() => Math.max(1, Math.ceil(sorted.value.length / props.pageSize)))
const pageRows = computed(() => sorted.value.slice((page.value - 1) * props.pageSize, page.value * props.pageSize))
const from = computed(() => (sorted.value.length ? (page.value - 1) * props.pageSize + 1 : 0))
const to = computed(() => Math.min(page.value * props.pageSize, sorted.value.length))

watch(() => props.rows, () => { page.value = 1 })
watch(totalPages, (n) => { if (page.value > n) page.value = n })

function display(c, row) {
  const v = row[c.key]
  return c.format ? c.format(v, row) : (v ?? '-')
}
</script>
