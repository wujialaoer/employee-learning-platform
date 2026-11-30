<script setup lang="ts">
import type { LearningStatusDistribution, StatisticsMetrics } from '@/api/statistics/types'
import MetricCard from './MetricCard.vue'

defineProps<{
  metrics: StatisticsMetrics
  distribution: LearningStatusDistribution
}>()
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
    <div class="distribution" aria-label="视频学习状态数量">
      <span>未开始 <strong>{{ distribution.notStartedCount }}</strong></span>
      <span>学习中 <strong>{{ distribution.inProgressCount }}</strong></span>
      <span>已完成 <strong>{{ distribution.completedCount }}</strong></span>
    </div>
  </section>
</template>

<style scoped>
.learning-overview {
  display: grid;
  gap: 16px;
  min-width: 0;
}

.metric-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}

.distribution {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 1px;
  overflow: hidden;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 13px;
  background: var(--elp-border, #e5eaf2);
}

.distribution > span {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 14px 16px;
  background: var(--elp-surface, #fff);
  color: var(--elp-muted, #64748b);
  font-size: 12px;
}

.distribution strong {
  color: var(--elp-navy, #101d3f);
  font-size: 20px;
}

.distribution > span:nth-child(1)::before,
.distribution > span:nth-child(2)::before,
.distribution > span:nth-child(3)::before {
  width: 7px;
  height: 7px;
  margin-right: auto;
  border-radius: 50%;
  content: '';
}

.distribution > span:nth-child(1)::before {
  background: #94a3b8;
}

.distribution > span:nth-child(2)::before {
  background: var(--elp-primary, #2563eb);
}

.distribution > span:nth-child(3)::before {
  background: var(--elp-success, #059669);
}

@media (max-width: 1000px) {
  .metric-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .distribution {
    grid-template-columns: 1fr;
  }
}
</style>
