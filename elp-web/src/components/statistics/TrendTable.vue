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
  gap: 0;
  min-width: 0;
}

.trend-table h2 {
  margin: 0;
  padding: 14px 20px;
  border-bottom: 1px solid var(--elp-hairline);
  color: var(--elp-text);
  font-size: 15px;
  font-weight: 600;
}

.empty {
  padding: 24px 16px;
  color: var(--elp-muted);
  font-size: 13px;
  text-align: center;
}

.trend-table :deep(.el-table) {
  border: 0;
}
</style>
