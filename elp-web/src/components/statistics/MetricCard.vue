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
.metric-card {
  display: grid;
  min-width: 0;
  padding: 14px 16px;
  border: 1px solid var(--elp-border);
  border-radius: var(--elp-radius);
  background: #fff;
}

.metric-label,
.metric-hint {
  color: var(--elp-muted);
  font-size: 12px;
  line-height: 1.5;
}

.metric-value {
  overflow: hidden;
  margin-top: 6px;
  color: var(--elp-text);
  font-size: 24px;
  font-variant-numeric: tabular-nums;
  font-weight: 600;
  line-height: 1.25;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.metric-hint {
  margin-top: 4px;
}
</style>
