<script setup lang="ts">
import { computed } from 'vue'

import type { StatisticsTrendItem } from '@/api/statistics/types'

const props = defineProps<{ items: StatisticsTrendItem[] }>()
const rows = computed(() => props.items.map((item) => ({
  ...item,
  width: Math.max(
    4,
    Math.round((item.learnerCount / Math.max(...props.items.map((entry) => entry.learnerCount), 1)) * 100),
  ),
})))
</script>

<template>
  <section class="admin-trend" aria-labelledby="admin-trend-title">
    <h2 id="admin-trend-title">学习人数趋势</h2>
    <p v-if="items.length === 0" class="empty">当前区间暂无趋势数据。</p>
    <div v-else class="bars" role="img" aria-label="按日期显示学习人数的柱状图，具体数值见下方表格">
      <div v-for="row in rows" :key="row.date" class="bar-row">
        <span class="date">{{ row.date }}</span>
        <span class="track"><span class="bar" :style="{ width: `${row.width}%` }" /></span>
        <strong>{{ row.learnerCount }}</strong>
      </div>
    </div>
    <el-table v-if="items.length" :data="items" stripe max-height="360">
      <el-table-column prop="date" label="日期" min-width="120" />
      <el-table-column prop="learnerCount" label="学习人数" min-width="120" />
      <el-table-column prop="learningSessionCount" label="学习次数" min-width="120" />
      <el-table-column prop="completedVideoCount" label="完成视频数" min-width="130" />
    </el-table>
  </section>
</template>

<style scoped>
.admin-trend {
  display: grid;
  gap: 14px;
  min-width: 0;
}

.admin-trend h2 {
  margin: 0;
  color: var(--elp-navy, #101d3f);
  font-size: 18px;
}

.empty {
  padding: 28px 18px;
  border: 1px dashed var(--elp-border, #e5eaf2);
  border-radius: 12px;
  background: var(--elp-surface-soft, #f8fafc);
  color: var(--elp-muted, #64748b);
  font-size: 13px;
  text-align: center;
}

.bars {
  display: grid;
  gap: 9px;
  padding: 16px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 13px;
  background: var(--elp-surface-soft, #f8fafc);
}

.bar-row {
  display: grid;
  grid-template-columns: 104px minmax(0, 1fr) 44px;
  align-items: center;
  gap: 10px;
}

.date {
  color: var(--elp-muted, #64748b);
  font-size: 12px;
}

.track {
  height: 12px;
  overflow: hidden;
  border-radius: 999px;
  background: #e2e8f0;
}

.bar {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #60a5fa, var(--elp-primary, #2563eb));
  transition: width 0.25s ease;
}

.bar-row strong {
  color: var(--elp-navy, #101d3f);
  font-size: 12px;
  text-align: right;
}

.admin-trend :deep(.el-table) {
  overflow: hidden;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 12px;
}

@media (max-width: 640px) {
  .bar-row {
    grid-template-columns: 82px minmax(0, 1fr) 34px;
    gap: 7px;
  }

  .date,
  .bar-row strong {
    font-size: 11px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .bar {
    transition: none;
  }
}
</style>
