<script setup lang="ts">
import { computed } from 'vue'

import type { LearningStatusDistribution } from '@/api/statistics/types'

const props = defineProps<{
  distribution: LearningStatusDistribution
  title?: string
}>()

const maxCount = computed(() =>
  Math.max(
    1,
    props.distribution.completedCount,
    props.distribution.inProgressCount,
    props.distribution.notStartedCount,
  ),
)

const rows = computed(() => [
  { key: 'completed', label: '已完成', count: props.distribution.completedCount, tone: 'g' },
  { key: 'in-progress', label: '学习中', count: props.distribution.inProgressCount, tone: 'o' },
  { key: 'not-started', label: '未开始', count: props.distribution.notStartedCount, tone: 'n' },
])

function widthStyle(count: number): { width: string } {
  if (count <= 0) return { width: '0%' }
  const ratio = Math.max(4, Math.round((count / maxCount.value) * 100))
  return { width: `${ratio}%` }
}
</script>

<template>
  <section class="ui-card status-dist" :aria-label="title || '学习状态分布'">
    <div class="ui-card-h">
      <h2>{{ title || '学习状态分布' }}</h2>
      <span class="ui-meta">按人数数量统计，不输出完成百分比</span>
    </div>
    <div class="ui-card-b dist-list">
      <div v-for="row in rows" :key="row.key" class="dist-item">
        <div class="dh">
          <span>{{ row.label }}</span>
          <b>{{ row.count }} 人</b>
        </div>
        <div class="dist-track" :class="row.tone" aria-hidden="true">
          <i :style="widthStyle(row.count)"></i>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.dist-list {
  display: grid;
  gap: 14px;
}

.dist-item .dh {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
  font-size: 13px;
}

.dist-item .dh b {
  font-variant-numeric: tabular-nums;
}

.dist-track {
  height: 10px;
  border-radius: 5px;
  background: #f1f2f4;
  overflow: hidden;
}

.dist-track i {
  display: block;
  height: 100%;
  border-radius: 5px;
}

.dist-track.g i {
  background: #1a9e55;
}

.dist-track.o i {
  background: #d97706;
}

.dist-track.n i {
  background: #94a3b8;
}
</style>
