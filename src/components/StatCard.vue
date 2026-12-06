<template>
  <div class="stat-card">
    <p class="stat-label">{{ label }}</p>
    <p class="stat-value">
      <slot>{{ value }}</slot>
    </p>
    <p class="stat-sub">{{ sub }}</p>
  </div>
</template>

<script setup>
defineProps({ label: String, value: [String, Number], sub: String })
</script>
