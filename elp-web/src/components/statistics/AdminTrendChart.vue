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
.admin-trend h2 { margin: 0 0 12px; font-size: 18px; }
.empty { color: #6b7280; }
.bars { display: grid; gap: 8px; margin-bottom: 16px; }
.bar-row { display: grid; grid-template-columns: 110px minmax(0, 1fr) 48px; align-items: center; gap: 10px; }
.date { color: #6b7280; font-size: 13px; }
.track { height: 14px; overflow: hidden; border-radius: 7px; background: #e5e7eb; }
.bar { display: block; height: 100%; border-radius: 7px; background: #409eff; }
.bar-row strong { text-align: right; }
</style>
