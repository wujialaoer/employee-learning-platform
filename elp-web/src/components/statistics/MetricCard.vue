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
  position: relative;
  display: grid;
  gap: 8px;
  min-width: 0;
  overflow: hidden;
  padding: 18px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 14px;
  background: var(--elp-surface, #fff);
  box-shadow: var(--elp-shadow-soft, 0 4px 16px rgb(15 23 42 / 5%));
}

.metric-card::before {
  position: absolute;
  top: 0;
  right: 0;
  left: 0;
  height: 3px;
  background: linear-gradient(90deg, var(--elp-primary, #2563eb), #60a5fa);
  content: '';
}

.metric-label,
.metric-hint {
  color: var(--elp-muted, #64748b);
  font-size: 12px;
  line-height: 1.5;
}

.metric-value {
  overflow: hidden;
  color: var(--elp-navy, #101d3f);
  font-size: 28px;
  line-height: 1.15;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.metric-hint {
  font-size: 11px;
}
</style>
