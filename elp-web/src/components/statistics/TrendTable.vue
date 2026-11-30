<script setup lang="ts">
import type { StatisticsTrendItem } from '@/api/statistics/types'

defineProps<{
  items: StatisticsTrendItem[]
  loading?: boolean
}>()
</script>

<template>
  <section class="trend-table" aria-labelledby="trend-title">
    <h2 id="trend-title">学习趋势</h2>
    <p v-if="loading" class="empty">正在加载趋势……</p>
    <el-empty v-else-if="items.length === 0" description="当前区间暂无学习数据" />
    <el-table v-else :data="items" stripe max-height="420">
      <el-table-column prop="date" label="日期" min-width="120" />
      <el-table-column prop="learnerCount" label="学习人数" min-width="120" />
      <el-table-column prop="learningSessionCount" label="学习次数" min-width="120" />
      <el-table-column prop="completedVideoCount" label="完成视频数" min-width="130" />
    </el-table>
  </section>
</template>

<style scoped>
.trend-table {
  display: grid;
  gap: 14px;
  min-width: 0;
  padding: 20px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: var(--elp-radius, 16px);
  background: var(--elp-surface, #fff);
  box-shadow: var(--elp-shadow-soft, 0 4px 16px rgb(15 23 42 / 5%));
}

.trend-table h2 {
  margin: 0;
  color: var(--elp-navy, #101d3f);
  font-size: 18px;
}

.empty {
  padding: 24px 16px;
  border: 1px dashed var(--elp-border, #e5eaf2);
  border-radius: 11px;
  color: var(--elp-muted, #64748b);
  font-size: 13px;
  text-align: center;
}

.trend-table :deep(.el-table) {
  overflow: hidden;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 11px;
}
</style>
