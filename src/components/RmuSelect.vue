<template>
  <div>
    <label v-if="label" class="field-label">{{ label }}</label>
    <select :value="modelValue" @change="$emit('update:modelValue', $event.target.value)" class="select-field">
      <option v-for="r in options" :key="r.id" :value="r.id">{{ r.id }} (peringkat {{ r.dea.rank }})</option>
    </select>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useDataStore } from '@/stores/dataStore'

defineProps({ modelValue: String, label: { type: String, default: 'Pilih RMU' } })
defineEmits(['update:modelValue'])
const store = useDataStore()
const options = computed(() => [...store.rmus].sort((a, b) => a.id.localeCompare(b.id, 'id', { numeric: true })))
</script>
