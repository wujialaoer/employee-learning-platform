<script setup lang="ts">
import { computed } from 'vue'

import type { LearningStatusDistribution, StatisticsMetrics } from '@/api/statistics/types'
import MetricCard from './MetricCard.vue'

const props = defineProps<{
  metrics: StatisticsMetrics
  distribution: LearningStatusDistribution
}>()

const maxDistribution = computed(() =>
  Math.max(
    props.distribution.notStartedCount,
    props.distribution.inProgressCount,
    props.distribution.completedCount,
    1,
  ),
)

const distributionRows = computed(() => [
  { label: '未开始', count: props.distribution.notStartedCount },
  { label: '学习中', count: props.distribution.inProgressCount },
  { label: '已完成', count: props.distribution.completedCount },
])

function barWidth(count: number): string {
  return `${Math.round((count / maxDistribution.value) * 100)}%`
}
</script>

<template>
  <section class="learning-overview" aria-label="学习统计概况">
    <div class="metric-grid">
      <MetricCard label="学习人数" :value="metrics.learnerCount" />
      <MetricCard label="学习中人数" :value="metrics.inProgressLearnerCount" />
      <MetricCard label="已完成人数" :value="metrics.completedLearnerCount" />
      <MetricCard label="已完成视频总数" :value="metrics.completedVideoCount" />
      <MetricCard label="学习次数" :value="metrics.learningSessionCount" />
      <MetricCard label="评分数" :value="metrics.ratingCount" />
      <MetricCard label="平均评分" :value="metrics.averageRating === null ? '暂无' : metrics.averageRating.toFixed(1)" />
    </div>
    <div class="dist" aria-label="视频学习状态数量">
      <div v-for="row in distributionRows" :key="row.label" class="row">
        <span>{{ row.label }}</span>
        <div class="bar" aria-hidden="true"><i :style="{ width: barWidth(row.count) }"></i></div>
        <strong class="num">{{ row.count }}</strong>
      </div>
    </div>
  </section>
</template>

<style scoped>
.learning-overview {
  display: grid;
  gap: 20px;
  min-width: 0;
}

.metric-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 12px;
}

.dist {
  display: grid;
  gap: 10px;
}

.dist .row {
  display: grid;
  grid-template-columns: 72px minmax(0, 1fr) 72px;
  align-items: center;
  gap: 12px;
  color: var(--elp-text-secondary);
  font-size: 13px;
}

.dist .bar {
  overflow: hidden;
  height: 8px;
  border-radius: 4px;
  background: var(--elp-hairline);
}

.dist .bar i {
  display: block;
  height: 100%;
  border-radius: 4px;
  background: var(--elp-primary);
}

.dist .num {
  color: var(--elp-text);
  font-variant-numeric: tabular-nums;
  font-weight: 600;
  text-align: right;
}
</style>
