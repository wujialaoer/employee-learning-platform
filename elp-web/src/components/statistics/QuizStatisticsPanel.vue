<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import {
  describeQuizError,
  getQuizStatistics,
  type QuizStatisticsData,
  type QuizStatisticsSort,
} from '@/api/quizzes'
import MetricCard from '@/components/statistics/MetricCard.vue'

const props = defineProps<{
  scope: 'OWN_COURSES' | 'ALL_COURSES'
  courseOptions: Array<{ id: string; title: string }>
  initialCourseId?: string
}>()

const data = ref<QuizStatisticsData | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载测验统计……')
const page = ref(1)
const pageSize = ref(20)
const sort = ref<QuizStatisticsSort>('latestSubmittedAt')
const filters = reactive({
  courseId: props.initialCourseId ?? '',
  quizId: '',
  userId: '',
  dateFrom: shanghaiDate(-29),
  dateTo: shanghaiDate(0),
})
let requestGeneration = 0

function shanghaiDate(offset: number): string {
  const date = new Date()
  date.setUTCDate(date.getUTCDate() + offset)
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
  }).formatToParts(date)
  const values = Object.fromEntries(parts.map((part) => [part.type, part.value]))
  return `${values.year}-${values.month}-${values.day}`
}

function formatDateTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
  }).format(date)
}

async function loadStatistics(): Promise<void> {
  if (filters.dateFrom && filters.dateTo && filters.dateFrom > filters.dateTo) {
    errorMessage.value = '开始日期不得晚于结束日期。'
    statusText.value = '请修正日期范围后重试。'
    return
  }
  const generation = ++requestGeneration
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载测验统计……'
  try {
    const result = await getQuizStatistics({
      courseId: filters.courseId || undefined,
      quizId: filters.quizId || undefined,
      userId: filters.userId || undefined,
      dateFrom: filters.dateFrom || undefined,
      dateTo: filters.dateTo || undefined,
      sort: sort.value,
      page: page.value,
      pageSize: pageSize.value,
    })
    if (generation !== requestGeneration) return
    data.value = result
    statusText.value = `汇总按全量筛选计算；当前显示第 ${result.page} 页，共 ${result.total} 名学员。`
  } catch (error) {
    if (generation !== requestGeneration) return
    errorMessage.value = describeQuizError(error).message
    statusText.value = '测验统计加载失败，请重试。'
  } finally {
    if (generation === requestGeneration) loading.value = false
  }
}

function applyFilters(): void {
  page.value = 1
  void loadStatistics()
}

function resetFilters(): void {
  filters.courseId = ''
  filters.quizId = ''
  filters.userId = ''
  filters.dateFrom = shanghaiDate(-29)
  filters.dateTo = shanghaiDate(0)
  sort.value = 'latestSubmittedAt'
  page.value = 1
  void loadStatistics()
}

function changePage(value: number): void {
  page.value = value
  void loadStatistics()
}

function changePageSize(): void {
  page.value = 1
  void loadStatistics()
}

function changeSort(): void {
  page.value = 1
  void loadStatistics()
}

onMounted(() => { void loadStatistics() })
</script>

<template>
  <section class="quiz-statistics" aria-labelledby="quiz-statistics-title">
    <div class="heading">
      <div>
        <h2 id="quiz-statistics-title">测验统计</h2>
        <p class="muted">
          {{ props.scope === 'OWN_COURSES' ? '仅统计本人课程，服务端自动限定数据范围。' : '管理员可查看全部课程的测验参与和成绩。' }}
          本区独立统计，不计入视频学习人数、完成人数或完成视频数。
        </p>
      </div>
      <el-button :loading="loading" :disabled="loading" @click="loadStatistics">刷新测验统计</el-button>
    </div>

    <form class="filters" @submit.prevent="applyFilters">
      <div class="filter-grid">
        <label>
          开始日期
          <input v-model="filters.dateFrom" name="dateFrom" type="date" :disabled="loading" />
        </label>
        <label>
          结束日期
          <input v-model="filters.dateTo" name="dateTo" type="date" :disabled="loading" />
        </label>
        <label>
          课程
          <select v-model="filters.courseId" name="courseId" :disabled="loading">
            <option value="">{{ props.scope === 'OWN_COURSES' ? '全部本人课程' : '全部课程' }}</option>
            <option v-for="course in props.courseOptions" :key="course.id" :value="course.id">{{ course.title }}</option>
          </select>
        </label>
        <label>
          测验 ID
          <input v-model="filters.quizId" name="quizId" type="text" placeholder="可选" :disabled="loading" />
        </label>
        <label>
          学员 ID
          <input v-model="filters.userId" name="userId" type="text" placeholder="可选" :disabled="loading" />
        </label>
      </div>
      <div class="filter-actions">
        <el-button type="primary" native-type="submit" :loading="loading">应用测验筛选</el-button>
        <el-button :disabled="loading" @click="resetFilters">重置测验筛选</el-button>
      </div>
    </form>

    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
    <p v-if="errorMessage" class="error" role="alert">{{ errorMessage }}</p>
    <el-alert v-if="errorMessage" type="error" :closable="false" show-icon title="测验统计加载失败">
      <el-button type="primary" plain :loading="loading" @click="loadStatistics">重试</el-button>
    </el-alert>
    <el-skeleton v-if="loading && !data" :rows="6" animated />

    <template v-else-if="data">
      <div class="metrics">
        <MetricCard label="参与人数" :value="data.participantCount" hint="筛选范围内已交卷的不同学员" />
        <MetricCard label="作答次数" :value="data.attemptCount" hint="筛选范围内全部已交卷作答" />
        <MetricCard label="平均分" :value="data.averageScore === null ? '暂无' : data.averageScore.toFixed(1)" hint="按全部已交卷作答计算" />
      </div>

      <div class="statistics-grid">
        <section class="distribution" aria-labelledby="score-distribution-title">
          <h3 id="score-distribution-title">分数分布</h3>
          <el-empty v-if="data.scoreDistribution.length === 0" description="暂无成绩分布" />
          <el-table v-else :data="data.scoreDistribution" stripe aria-label="测验分数分布">
            <el-table-column prop="range" label="分数区间" min-width="100" />
            <el-table-column prop="count" label="作答次数" min-width="100" />
          </el-table>
        </section>

        <section class="learners" aria-labelledby="quiz-learner-detail-title">
          <div class="table-heading">
            <h3 id="quiz-learner-detail-title">学员成绩明细</h3>
            <el-select v-model="sort" class="quiz-sort-select" :disabled="loading" @change="changeSort">
              <el-option label="按最近交卷时间" value="latestSubmittedAt" />
              <el-option label="按作答次数" value="attemptCount" />
              <el-option label="按最近成绩" value="latestScore" />
              <el-option label="按学员名称" value="displayName" />
            </el-select>
          </div>
          <el-empty v-if="data.items.length === 0" description="暂无符合条件的学员成绩" />
          <el-table v-else :data="data.items" stripe v-loading="loading" aria-label="测验学员成绩明细">
            <el-table-column prop="learner.displayName" label="学员" min-width="140" />
            <el-table-column prop="attemptCount" label="作答次数" min-width="100" />
            <el-table-column prop="latestScore" label="最近成绩" min-width="100" />
            <el-table-column label="最近交卷时间" min-width="175">
              <template #default="{ row }">{{ formatDateTime(row.latestSubmittedAt) }}</template>
            </el-table-column>
          </el-table>
          <el-select v-if="data.total > 0" v-model="pageSize" class="page-size" :disabled="loading" @change="changePageSize">
            <el-option label="每页 10 条" :value="10" />
            <el-option label="每页 20 条" :value="20" />
            <el-option label="每页 50 条" :value="50" />
            <el-option label="每页 100 条" :value="100" />
          </el-select>
          <el-pagination
            v-if="data.total > 0"
            :current-page="page"
            :page-size="pageSize"
            :total="data.total"
            :disabled="loading"
            layout="prev, pager, next, total"
            @current-change="changePage"
          />
        </section>
      </div>
    </template>
  </section>
</template>

<style scoped>
.quiz-statistics {
  display: grid;
  gap: 18px;
  min-width: 0;
  padding: 22px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: var(--elp-radius, 16px);
  background: var(--elp-surface, #fff);
  box-shadow: var(--elp-shadow-soft, 0 4px 16px rgb(15 23 42 / 5%));
}

.heading,
.table-heading,
.filter-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.heading h2,
.table-heading h3,
.distribution h3 {
  margin: 0;
  color: var(--elp-navy, #101d3f);
}

.heading h2 {
  font-size: 19px;
}

.table-heading h3,
.distribution h3 {
  font-size: 15px;
}

.muted,
.status {
  margin: 0;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
  line-height: 1.65;
}

.error {
  margin: 0;
  padding: 9px 11px;
  border: 1px solid #fecaca;
  border-radius: 9px;
  background: #fef2f2;
  color: #b91c1c;
  font-size: 12px;
}

.filters {
  display: grid;
  gap: 14px;
  padding: 16px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 13px;
  background: var(--elp-surface-soft, #f8fafc);
}

.filter-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
}

.filter-grid label {
  display: grid;
  gap: 7px;
  color: #334155;
  font-size: 12px;
  font-weight: 600;
}

.filter-grid input,
.filter-grid select {
  width: 100%;
  min-width: 0;
  height: 38px;
  padding: 0 10px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 9px;
  background: var(--elp-surface, #fff);
  color: var(--elp-text, #172033);
  font-size: 12px;
}

.filter-grid input:focus,
.filter-grid select:focus {
  border-color: #93c5fd;
  outline: 3px solid rgb(37 99 235 / 10%);
}

.filter-actions {
  justify-content: flex-start;
}

.metrics {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}

.statistics-grid {
  display: grid;
  grid-template-columns: minmax(220px, 0.7fr) minmax(0, 2fr);
  gap: 16px;
}

.distribution,
.learners {
  display: grid;
  align-content: start;
  gap: 12px;
  min-width: 0;
  padding: 16px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 13px;
  background: var(--elp-surface, #fff);
}

.distribution :deep(.el-table),
.learners :deep(.el-table) {
  overflow: hidden;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 10px;
}

.quiz-sort-select {
  width: 190px;
}

.page-size {
  width: 150px;
}

.learners :deep(.el-pagination) {
  justify-content: flex-end;
  flex-wrap: wrap;
  gap: 6px;
}

@media (max-width: 1100px) {
  .filter-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }

  .statistics-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 760px) {
  .quiz-statistics {
    padding: 16px;
  }

  .filter-grid,
  .metrics {
    grid-template-columns: 1fr;
  }
}
</style>
