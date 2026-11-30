<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { describeManagementError, getEnabledCategories, listCourses } from '@/api/management/courses'
import type { CategoryData, CourseListData } from '@/api/management/types'
import { getStatisticsOverview, getStatisticsTrends } from '@/api/statistics/overview'
import type { StatisticsOverviewData, StatisticsTrendData } from '@/api/statistics/types'
import LearningOverview from '@/components/statistics/LearningOverview.vue'
import QuizStatisticsPanel from '@/components/statistics/QuizStatisticsPanel.vue'
import CourseLearnersDrawer from '@/components/statistics/CourseLearnersDrawer.vue'
import LearnerCourseDrawer from '@/components/statistics/LearnerCourseDrawer.vue'
import TrendTable from '@/components/statistics/TrendTable.vue'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const overview = ref<StatisticsOverviewData | null>(null)
const trends = ref<StatisticsTrendData | null>(null)
const categories = ref<CategoryData[]>([])
const courseOptions = ref<Array<{ id: string; title: string }>>([])
const loading = ref(false)
const optionsLoading = ref(false)
const optionsError = ref('')
const errorMessage = ref('')
const statusText = ref('正在加载讲师统计……')
const drawerOpen = ref(false)
const drawerCourse = ref({ id: '', title: '' })
const learnerDrawerOpen = ref(false)
const selectedLearner = ref({ id: '', name: '' })
const filters = reactive({ dateFrom: shanghaiDate(-29), dateTo: shanghaiDate(0), courseId: '', categoryId: '' })

function shanghaiDate(offset: number): string {
  const date = new Date()
  date.setUTCDate(date.getUTCDate() + offset)
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
  }).formatToParts(date)
  const values = Object.fromEntries(parts.map((part) => [part.type, part.value]))
  return `${values.year}-${values.month}-${values.day}`
}

async function loadAllCourseOptions(): Promise<CourseListData['items']> {
  const items: CourseListData['items'] = []
  let page = 1
  let totalPages = 1
  do {
    const data = await listCourses({ page, pageSize: 100 })
    items.push(...data.items)
    totalPages = data.totalPages || Math.ceil(data.total / data.pageSize)
    page += 1
    if (data.items.length === 0) break
  } while (page <= totalPages)
  return items
}

async function loadOptions(): Promise<void> {
  if (optionsLoading.value) return
  optionsLoading.value = true
  optionsError.value = ''
  try {
    const [categoryData, courseItems] = await Promise.all([
      getEnabledCategories(),
      loadAllCourseOptions(),
    ])
    categories.value = categoryData
    courseOptions.value = courseItems.map((item) => ({ id: item.courseId, title: item.courseTitle }))
  } catch (error) {
    optionsError.value = describeManagementError(error).message
  } finally {
    optionsLoading.value = false
  }
}

async function loadStatistics(): Promise<void> {
  if (loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载讲师统计……'
  try {
    const query = {
      dateFrom: filters.dateFrom,
      dateTo: filters.dateTo,
      courseId: filters.courseId || undefined,
      categoryId: filters.categoryId || undefined,
    }
    const [overviewData, trendData] = await Promise.all([
      getStatisticsOverview(query),
      getStatisticsTrends(query),
    ])
    overview.value = overviewData
    trends.value = trendData
    statusText.value = `统计区间：${overviewData.dateRange.from} 至 ${overviewData.dateRange.to}`
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/lecturer/statistics'))
      return
    }
    errorMessage.value = error instanceof Error ? error.message : '讲师统计加载失败'
    statusText.value = '讲师统计加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

function applyFilters(): void {
  void loadStatistics()
}

function resetFilters(): void {
  filters.dateFrom = shanghaiDate(-29)
  filters.dateTo = shanghaiDate(0)
  filters.courseId = ''
  filters.categoryId = ''
  void loadStatistics()
}

function openLearners(courseId: string, title: string): void {
  drawerCourse.value = { id: courseId, title }
  drawerOpen.value = true
}

function openLearnerDetail(learnerId: string, learnerName: string): void {
  selectedLearner.value = { id: learnerId, name: learnerName }
  learnerDrawerOpen.value = true
}

onMounted(() => {
  void loadOptions()
  void loadStatistics()
})
</script>

<template>
  <main class="page-stack statistics-page">
    <header class="page-heading">
      <div class="page-heading-copy">
        <span class="page-eyebrow">教学统计</span>
        <h1>讲师统计</h1>
        <p class="muted">仅统计本人课程；数量口径与管理员工作台一致。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadStatistics">刷新</el-button>
      </div>
    </header>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>

    <section class="table-panel statistics-filter-panel" aria-labelledby="statistics-filter-title">
      <el-form class="table-toolbar filter-toolbar" label-position="top" @submit.prevent="applyFilters">
        <div class="toolbar-heading">
          <h2 id="statistics-filter-title">统计筛选</h2>
          <p>设置时间范围与课程维度，所有概览同步更新。</p>
        </div>
        <div class="filter-grid">
          <el-form-item label="开始日期"><el-input v-model="filters.dateFrom" name="dateFrom" type="date" /></el-form-item>
          <el-form-item label="结束日期"><el-input v-model="filters.dateTo" name="dateTo" type="date" /></el-form-item>
          <el-form-item label="课程">
            <el-select v-model="filters.courseId" name="courseId" clearable placeholder="全部本人课程" class="full-width">
              <el-option v-for="course in courseOptions" :key="course.id" :label="course.title" :value="course.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="分类">
            <el-select v-model="filters.categoryId" name="categoryId" clearable placeholder="全部分类" class="full-width">
              <el-option v-for="category in categories" :key="category.id" :label="category.name" :value="category.id" />
            </el-select>
          </el-form-item>
        </div>
        <div class="filter-actions">
          <el-button type="primary" native-type="submit" :loading="loading">应用筛选</el-button>
          <el-button :disabled="loading" @click="resetFilters">重置</el-button>
        </div>
      </el-form>
      <el-alert
        v-if="optionsError"
        class="options-error"
        type="error"
        :closable="false"
        show-icon
        title="筛选选项加载失败"
        :description="optionsError"
      >
        <el-button type="primary" plain :loading="optionsLoading" @click="loadOptions">重试筛选选项</el-button>
      </el-alert>
    </section>

    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="统计加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadStatistics">重新加载</el-button>
    </el-alert>
    <div v-if="loading && !overview" class="surface-panel skeleton-panel">
      <el-skeleton :rows="8" animated aria-label="正在加载讲师统计" />
    </div>

    <template v-else-if="overview">
      <section class="overview-section" aria-labelledby="overview-title">
        <div class="panel-heading">
          <div>
            <h2 id="overview-title">学习概览</h2>
            <p>当前筛选范围内的学习人数、视频与评分数量。</p>
          </div>
          <p class="scope">数据范围：{{ overview.scope === 'OWN_COURSES' ? '本人课程' : '全部课程' }}</p>
        </div>
        <LearningOverview :metrics="overview.metrics" :distribution="overview.learningStatusDistribution" />
      </section>

      <section class="surface-panel trend-panel" aria-label="学习趋势">
        <TrendTable :items="trends?.items ?? []" :loading="loading" />
      </section>

      <section class="table-panel" aria-labelledby="course-ranking-title">
        <div class="table-toolbar">
          <div class="panel-heading">
            <div>
              <h2 id="course-ranking-title">课程排行</h2>
              <p>对比各课程的学习与评分表现。</p>
            </div>
          </div>
        </div>
        <div v-if="overview.courseRankings.length === 0" class="page-empty table-empty">
          <strong>当前区间暂无课程排行</strong>
          <p>可以调整时间范围或课程筛选条件后再试。</p>
        </div>
        <el-table v-else :data="overview.courseRankings" stripe>
          <el-table-column prop="courseTitle" label="课程" min-width="180" />
          <el-table-column prop="lecturer.displayName" label="讲师" min-width="120" />
          <el-table-column prop="learnerCount" label="学习人数" min-width="110" />
          <el-table-column prop="inProgressLearnerCount" label="学习中人数" min-width="120" />
          <el-table-column prop="completedLearnerCount" label="已完成人数" min-width="120" />
          <el-table-column prop="completedVideoCount" label="完成视频数" min-width="120" />
          <el-table-column prop="ratingCount" label="评分数" min-width="120" />
          <el-table-column label="平均评分" min-width="110">
            <template #default="{ row }">{{ row.averageRating === null ? '暂无' : row.averageRating.toFixed(1) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="120" fixed="right">
            <template #default="{ row }"><el-button link type="primary" @click="openLearners(row.courseId, row.courseTitle)">学员明细</el-button></template>
          </el-table-column>
        </el-table>
      </section>

      <section class="table-panel" aria-labelledby="course-comparison-title">
        <div class="table-toolbar">
          <div class="panel-heading">
            <div>
              <h2 id="course-comparison-title">课程完成人数对比</h2>
              <p>比较当前区间与上一等长区间的完成人数。</p>
            </div>
          </div>
        </div>
        <div v-if="overview.completedCourseComparison.length === 0" class="page-empty table-empty">
          <strong>当前区间暂无完成对比</strong>
          <p>课程产生完成记录后，可在这里查看区间变化。</p>
        </div>
        <el-table v-else :data="overview.completedCourseComparison" stripe>
          <el-table-column prop="courseTitle" label="课程" min-width="220" />
          <el-table-column prop="completedLearnerCount" label="当前区间完成人数" min-width="170" />
          <el-table-column prop="previousCompletedLearnerCount" label="上一等长区间完成人数" min-width="190" />
        </el-table>
      </section>

      <section class="surface-panel comment-summary-panel" aria-labelledby="comment-summary-title">
        <div class="panel-heading">
          <div>
            <h2 id="comment-summary-title">评论摘要</h2>
          </div>
        </div>
        <p>公开评论 {{ overview.commentSummary.visibleCount }} 条；隐藏评论 {{ overview.commentSummary.hiddenCount }} 条不进入公开列表，不影响评分。</p>
      </section>
    </template>

    <section class="surface-panel quiz-panel" aria-label="测验统计">
      <QuizStatisticsPanel scope="OWN_COURSES" :course-options="courseOptions" />
    </section>

    <CourseLearnersDrawer
      v-model="drawerOpen"
      :course-id="drawerCourse.id"
      :course-title="drawerCourse.title"
      @view-learner="openLearnerDetail"
    />
    <LearnerCourseDrawer
      v-model="learnerDrawerOpen"
      :user-id="selectedLearner.id"
      :learner-name="selectedLearner.name"
      :course-options="courseOptions"
      :category-options="categories"
    />
  </main>
</template>

<style scoped>
.statistics-page {
  min-width: 0;
}

.page-eyebrow {
  display: block;
  margin-bottom: 7px;
  color: var(--elp-primary);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 2px;
}

.page-status,
.scope {
  margin: 0;
  color: var(--elp-muted);
  font-size: 13px;
}

.page-status {
  min-height: 20px;
}

.statistics-filter-panel,
.filter-toolbar {
  min-width: 0;
}

.filter-toolbar {
  align-items: flex-end;
}

.toolbar-heading {
  flex: 0 0 180px;
  min-width: 0;
}

.toolbar-heading h2 {
  margin: 0;
  color: var(--elp-navy);
  font-size: 16px;
}

.toolbar-heading p {
  margin: 5px 0 0;
  color: var(--elp-muted);
  font-size: 11px;
  line-height: 1.6;
}

.filter-grid {
  display: grid;
  flex: 1 1 620px;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0 16px;
  min-width: 0;
}

.filter-toolbar :deep(.el-form-item) {
  min-width: 0;
  margin-bottom: 0;
}

.filter-toolbar :deep(.el-input),
.filter-toolbar :deep(.el-select) {
  width: 100%;
}

.full-width {
  width: 100%;
}

.filter-actions {
  display: flex;
  flex: 0 0 auto;
  flex-wrap: wrap;
  gap: 8px;
}

.options-error {
  margin: 16px 20px;
}

.skeleton-panel,
.comment-summary-panel {
  min-width: 0;
  padding: 22px;
}

.overview-section {
  min-width: 0;
}

.overview-section .panel-heading {
  margin-bottom: 16px;
}

.overview-section :deep(.learning-overview) {
  gap: 18px;
}

.overview-section :deep(.metric-grid) {
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 14px;
}

.overview-section :deep(.metric-card) {
  min-width: 0;
  padding: 18px;
  border-color: var(--elp-border);
  border-radius: 14px;
  background: var(--elp-surface);
  box-shadow: var(--elp-shadow-soft);
}

.overview-section :deep(.metric-label),
.overview-section :deep(.metric-hint) {
  color: var(--elp-muted);
}

.overview-section :deep(.metric-value) {
  color: var(--elp-navy);
}

.overview-section :deep(.distribution) {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 1px;
  padding: 0;
  overflow: hidden;
  border: 1px solid var(--elp-border);
  border-radius: 12px;
  background: var(--elp-border);
}

.overview-section :deep(.distribution > span) {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  background: var(--elp-surface);
  color: var(--elp-muted);
  font-size: 13px;
}

.overview-section :deep(.distribution strong) {
  margin: 0;
  color: var(--elp-primary-dark);
  font-size: 22px;
}

.trend-panel {
  min-width: 0;
  padding: 22px;
}

.trend-panel :deep(.trend-table) {
  min-width: 0;
  padding: 0;
  border: 0;
  border-radius: 0;
  background: transparent;
  box-shadow: none;
}

.trend-panel :deep(.trend-table h2) {
  margin: 0 0 16px;
  color: var(--elp-navy);
  font-size: 18px;
}

.trend-panel :deep(.trend-table .empty) {
  color: var(--elp-muted);
}

.trend-panel :deep(.el-empty) {
  padding: 32px 20px;
}

.comment-summary-panel p {
  margin: 0;
  color: var(--elp-text);
  font-size: 13px;
  line-height: 1.7;
}

.quiz-panel {
  min-width: 0;
  overflow: hidden;
}

.quiz-panel :deep(.quiz-statistics) {
  gap: 18px;
  padding: 22px;
  border: 0;
  border-radius: 0;
  background: var(--elp-surface);
}

.quiz-panel :deep(.heading h2),
.quiz-panel :deep(.table-heading h3),
.quiz-panel :deep(.distribution h3) {
  color: var(--elp-navy);
}

.quiz-panel :deep(.muted),
.quiz-panel :deep(.status) {
  color: var(--elp-muted);
}

.quiz-panel :deep(.error) {
  color: var(--elp-danger);
}

.quiz-panel :deep(.filters),
.quiz-panel :deep(.distribution),
.quiz-panel :deep(.learners) {
  border-color: var(--elp-border);
  border-radius: 14px;
  background: var(--elp-surface-soft);
}

.quiz-panel :deep(.filter-grid input),
.quiz-panel :deep(.filter-grid select) {
  min-width: 0;
  border-color: var(--elp-border);
  border-radius: var(--elp-radius-sm);
  background: var(--elp-surface);
  color: var(--elp-text);
}

.quiz-panel :deep(.metric-card) {
  border-color: var(--elp-border);
  border-radius: 14px;
  background: var(--elp-surface-soft);
}

.quiz-panel :deep(.metric-label),
.quiz-panel :deep(.metric-hint) {
  color: var(--elp-muted);
}

.quiz-panel :deep(.metric-value) {
  color: var(--elp-navy);
}

.table-empty {
  border: 0;
  border-radius: 0;
  box-shadow: none;
}

@media (max-width: 1180px) {
  .toolbar-heading,
  .filter-grid {
    flex-basis: 100%;
  }

  .filter-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .overview-section :deep(.metric-grid) {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 820px) {
  .overview-section :deep(.distribution) {
    grid-template-columns: 1fr;
  }

  .trend-panel,
  .skeleton-panel,
  .comment-summary-panel,
  .quiz-panel :deep(.quiz-statistics) {
    padding: 18px;
  }
}

@media (max-width: 640px) {
  .page-heading {
    align-items: flex-start;
    flex-direction: column;
  }

  .page-actions {
    width: 100%;
  }

  .filter-toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .filter-grid,
  .overview-section :deep(.metric-grid) {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 460px) {
  .filter-actions :deep(.el-button) {
    flex: 1;
  }
}
</style>
