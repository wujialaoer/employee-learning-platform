<script setup lang="ts">
defineProps<{
  label: string
  value: number | string
  hint?: string
}>()
</script>

<template>
  <article class="metric-card">
    <span class="metric-label">{{ label }}</span>
    <strong class="metric-value">{{ value }}</strong>
    <span v-if="hint" class="metric-hint">{{ hint }}</span>
  </article>
</template>

<style scoped>
.metric-card { display: grid; gap: 8px; padding: 16px; border: 1px solid #e5e7eb; border-radius: 10px; background: #fff; }
.metric-label, .metric-hint { color: #6b7280; font-size: 13px; }
.metric-value { font-size: 28px; line-height: 1.1; }
</style>
