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
      <MetricCard label="公开评价数" :value="metrics.reviewCount" />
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
.learning-overview { display: grid; gap: 16px; }
.metric-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.distribution { display: flex; flex-wrap: wrap; gap: 24px; padding: 14px 16px; border-radius: 8px; background: #f9fafb; }
.distribution strong { margin-left: 8px; font-size: 20px; }
@media (max-width: 1000px) { .metric-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
