<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { getAdminCategories } from '@/api/admin/categories'
import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { describeManagementError, listCourses } from '@/api/management/courses'
import type { CategoryData, CourseListData } from '@/api/management/types'
import { getStatisticsOverview, getStatisticsTrends } from '@/api/statistics/overview'
import type { StatisticsOverviewData, StatisticsTrendData } from '@/api/statistics/types'
import { getAdminCourseStatistics } from '@/api/statistics/admin'
import type { CourseStatisticsListData } from '@/api/statistics/admin'
import AdminTrendChart from '@/components/statistics/AdminTrendChart.vue'
import CourseLearnersDrawer from '@/components/statistics/CourseLearnersDrawer.vue'
import LearnerCourseDrawer from '@/components/statistics/LearnerCourseDrawer.vue'
import LearningOverview from '@/components/statistics/LearningOverview.vue'
import QuizStatisticsPanel from '@/components/statistics/QuizStatisticsPanel.vue'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const overview = ref<StatisticsOverviewData | null>(null)
const trends = ref<StatisticsTrendData | null>(null)
const courseStats = ref<CourseStatisticsListData | null>(null)
const categories = ref<CategoryData[]>([])
const courseOptions = ref<Array<{ id: string; title: string }>>([])
const lecturerOptions = ref<Array<{ id: string; displayName: string }>>([])
const loading = ref(false)
const courseLoading = ref(false)
const optionsLoading = ref(false)
const optionsError = ref('')
const errorMessage = ref('')
const courseError = ref('')
const statusText = ref('正在加载管理员统计……')
const filters = reactive({
  dateFrom: shanghaiDate(-29), dateTo: shanghaiDate(0), courseId: '', categoryId: '',
  lecturerId: '', keyword: '',
})
const sort = ref<'learnerCount' | 'completedLearnerCount' | 'completedVideoCount' | 'averageRating'>('learnerCount')
const page = ref(1)
const pageSize = ref(20)
const drawerOpen = ref(false)
const drawerCourse = ref({ id: '', title: '' })
const learnerDrawerOpen = ref(false)
const selectedLearner = ref({ id: '', name: '' })
let overviewRequestGeneration = 0
let courseStatsRequestGeneration = 0

function shanghaiDate(offset: number): string {
  const date = new Date()
  date.setUTCDate(date.getUTCDate() + offset)
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
  }).formatToParts(date)
  const values = Object.fromEntries(parts.map((part) => [part.type, part.value]))
  return `${values.year}-${values.month}-${values.day}`
}

function commonQuery() {
  return {
    dateFrom: filters.dateFrom,
    dateTo: filters.dateTo,
    courseId: filters.courseId || undefined,
    categoryId: filters.categoryId || undefined,
    lecturerId: filters.lecturerId || undefined,
  }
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
      getAdminCategories(),
      loadAllCourseOptions(),
    ])
    categories.value = categoryData
    courseOptions.value = courseItems.map((item) => ({ id: item.courseId, title: item.courseTitle }))
    const lecturers = new Map(courseItems.map((item) => [item.lecturer.id, item.lecturer]))
    lecturerOptions.value = [...lecturers.values()]
  } catch (error) {
    optionsError.value = describeManagementError(error).message
  } finally {
    optionsLoading.value = false
  }
}

async function loadCourseStats(): Promise<void> {
  const generation = ++courseStatsRequestGeneration
  const query = {
    ...commonQuery(),
    keyword: filters.keyword || undefined,
    sort: sort.value,
    page: page.value,
    pageSize: pageSize.value,
  }
  courseLoading.value = true
  courseError.value = ''
  try {
    const result = await getAdminCourseStatistics(query)
    if (generation !== courseStatsRequestGeneration) return
    courseStats.value = result
  } catch (error) {
    if (generation !== courseStatsRequestGeneration) return
    courseError.value = error instanceof Error ? error.message : '课程统计加载失败'
  } finally {
    if (generation === courseStatsRequestGeneration) courseLoading.value = false
  }
}

async function loadAll(): Promise<void> {
  const generation = ++overviewRequestGeneration
  courseStatsRequestGeneration += 1
  courseLoading.value = false
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载管理员统计……'
  try {
    const query = commonQuery()
    const [overviewData, trendData] = await Promise.all([
      getStatisticsOverview(query),
      getStatisticsTrends(query),
    ])
    if (generation !== overviewRequestGeneration) return
    overview.value = overviewData
    trends.value = trendData
    statusText.value = `统计区间：${overviewData.dateRange.from} 至 ${overviewData.dateRange.to}`
    await loadCourseStats()
  } catch (error) {
    if (generation !== overviewRequestGeneration) return
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/admin/statistics'))
      return
    }
    errorMessage.value = error instanceof Error ? error.message : '管理员统计加载失败'
    statusText.value = '管理员统计加载失败，请重试。'
  } finally {
    if (generation === overviewRequestGeneration) loading.value = false
  }
}

function applyFilters(): void {
  page.value = 1
  void loadAll()
}

function resetFilters(): void {
  Object.assign(filters, {
    dateFrom: shanghaiDate(-29), dateTo: shanghaiDate(0), courseId: '', categoryId: '',
    lecturerId: '', keyword: '',
  })
  sort.value = 'learnerCount'
  page.value = 1
  void loadAll()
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
  void loadAll()
})
</script>

<template>
  <main class="page-stack admin-statistics">
    <header class="page-heading">
      <div class="page-heading-copy">
        <span class="page-eyebrow">平台管理 / 学习统计</span>
        <h1>管理员统计</h1>
        <p class="muted">平台全量口径与讲师统计一致；不展示完成百分比。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadAll">刷新</el-button>
      </div>
    </header>

    <section class="surface-panel filter-panel" aria-labelledby="statistics-filter-title">
      <div class="panel-heading">
        <div>
          <h2 id="statistics-filter-title">统计筛选</h2>
          <p>按日期、课程、分类和讲师查看平台学习数据。</p>
        </div>
      </div>
      <el-form label-position="top" @submit.prevent="applyFilters">
        <div class="filter-grid">
          <el-form-item label="开始日期"><el-input v-model="filters.dateFrom" type="date" /></el-form-item>
          <el-form-item label="结束日期"><el-input v-model="filters.dateTo" type="date" /></el-form-item>
          <el-form-item label="课程">
            <el-select v-model="filters.courseId" clearable placeholder="全部课程" class="full-width">
              <el-option v-for="course in courseOptions" :key="course.id" :label="course.title" :value="course.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="分类">
            <el-select v-model="filters.categoryId" clearable placeholder="全部分类" class="full-width">
              <el-option v-for="category in categories" :key="category.id" :label="category.name" :value="category.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="讲师">
            <el-select v-model="filters.lecturerId" clearable placeholder="全部讲师" class="full-width">
              <el-option v-for="lecturer in lecturerOptions" :key="lecturer.id" :label="lecturer.displayName" :value="lecturer.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="课程名称关键词"><el-input v-model="filters.keyword" clearable /></el-form-item>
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

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert v-if="errorMessage" type="error" :closable="false" show-icon title="统计加载失败" :description="errorMessage" />
    <section v-if="loading && !overview" class="surface-panel state-panel" aria-label="正在加载管理员统计">
      <el-skeleton :rows="8" animated />
    </section>

    <template v-else-if="overview">
      <section class="surface-panel overview-panel">
        <LearningOverview :metrics="overview.metrics" :distribution="overview.learningStatusDistribution" />
      </section>

      <section class="table-panel trend-panel" aria-label="学习人数趋势与明细">
        <AdminTrendChart :items="trends?.items ?? []" />
      </section>

      <section class="table-panel course-statistics-panel" aria-labelledby="course-statistics-title">
        <div class="table-toolbar">
          <div class="panel-heading table-heading">
            <div>
              <h2 id="course-statistics-title">课程统计与排行</h2>
              <p>按当前筛选区间汇总，可进入课程查看学员明细。</p>
            </div>
          </div>
          <el-select
            v-model="sort"
            class="sort-select"
            aria-label="课程统计排序"
            @change="page = 1; loadCourseStats()"
          >
            <el-option label="按学习人数" value="learnerCount" />
            <el-option label="按已完成人数" value="completedLearnerCount" />
            <el-option label="按完成视频数" value="completedVideoCount" />
            <el-option label="按平均评分" value="averageRating" />
          </el-select>
        </div>
        <div v-if="courseError" class="panel-message">
          <el-alert type="error" :closable="false" show-icon title="课程统计加载失败" :description="courseError" />
        </div>
        <el-skeleton v-else-if="courseLoading && !courseStats" class="table-skeleton" :rows="6" animated />
        <div v-else-if="courseStats && courseStats.items.length === 0" class="page-empty page-empty--inset">
          <strong>暂无符合条件的课程统计</strong>
          <p>可以调整日期、课程或关键词后重新应用筛选。</p>
        </div>
        <div v-else-if="courseStats" class="table-scroll">
          <el-table :data="courseStats.items" stripe v-loading="courseLoading" aria-label="课程统计与排行">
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
        </div>
        <div v-if="courseStats && courseStats.total > 0" class="table-footer table-pagination">
          <el-pagination
            :current-page="page" :page-size="pageSize" :total="courseStats.total"
            layout="prev, pager, next, total" @current-change="page = $event; loadCourseStats()"
          />
        </div>
      </section>

      <section class="table-panel" aria-labelledby="course-comparison-title">
        <div class="table-toolbar">
          <div class="panel-heading table-heading">
            <div>
              <h2 id="course-comparison-title">课程完成人数对比</h2>
              <p>对比当前区间与上一等长区间的完成人数。</p>
            </div>
          </div>
        </div>
        <div v-if="overview.completedCourseComparison.length === 0" class="page-empty page-empty--inset">
          <strong>当前区间暂无完成对比</strong>
          <p>筛选区间内产生完成记录后，这里会显示对比数据。</p>
        </div>
        <div v-else class="table-scroll">
          <el-table :data="overview.completedCourseComparison" stripe aria-label="课程完成人数对比">
            <el-table-column prop="courseTitle" label="课程" min-width="220" />
            <el-table-column prop="completedLearnerCount" label="当前区间完成人数" min-width="170" />
            <el-table-column prop="previousCompletedLearnerCount" label="上一等长区间完成人数" min-width="190" />
          </el-table>
        </div>
      </section>
    </template>

    <section class="quiz-panel table-panel" aria-label="测验统计">
      <QuizStatisticsPanel scope="ALL_COURSES" :course-options="courseOptions" />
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
.admin-statistics {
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

.page-status {
  min-height: 20px;
  margin: 0;
  color: var(--elp-muted);
  font-size: 13px;
}

.filter-panel,
.state-panel,
.overview-panel {
  padding: 20px;
}

.filter-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0 16px;
  min-width: 0;
}

.filter-grid :deep(.el-form-item) {
  min-width: 0;
}

.filter-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 10px;
}

.options-error {
  margin-top: 16px;
}

.full-width {
  width: 100%;
}

.overview-panel :deep(.metric-card) {
  border-color: var(--elp-border);
  border-radius: var(--elp-radius-sm);
  background: var(--elp-surface);
  box-shadow: none;
}

.overview-panel :deep(.metric-label),
.overview-panel :deep(.metric-hint) {
  color: var(--elp-muted);
}

.overview-panel :deep(.metric-value) {
  color: var(--elp-navy);
}

.overview-panel :deep(.distribution) {
  border: 1px solid var(--elp-border);
  border-radius: var(--elp-radius-sm);
  background: var(--elp-surface-soft);
  color: var(--elp-muted);
}

.trend-panel {
  padding: 22px;
  overflow-x: auto;
}

.trend-panel :deep(.admin-trend) {
  min-width: 0;
}

.trend-panel :deep(.admin-trend h2) {
  color: var(--elp-navy);
}

.trend-panel :deep(.admin-trend .empty),
.trend-panel :deep(.admin-trend .date) {
  color: var(--elp-muted);
}

.trend-panel :deep(.admin-trend .track) {
  background: var(--elp-border);
}

.trend-panel :deep(.admin-trend .bar) {
  background: var(--elp-primary);
}

.table-heading {
  margin-bottom: 0;
}

.sort-select {
  width: 200px;
  max-width: 100%;
}

.panel-message,
.table-skeleton {
  padding: 20px;
}

.page-empty--inset {
  margin: 20px;
  border: 0;
  background: var(--elp-surface-soft);
}

.table-scroll {
  width: 100%;
  min-width: 0;
  overflow-x: auto;
}

.table-pagination :deep(.el-pagination) {
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 8px 4px;
}

.quiz-panel {
  min-width: 0;
}

.quiz-panel :deep(.quiz-statistics) {
  gap: 18px;
  padding: 22px;
  border: 0;
  background: transparent;
  box-shadow: none;
}

.quiz-panel :deep(.quiz-statistics .heading h2),
.quiz-panel :deep(.quiz-statistics .table-heading h3),
.quiz-panel :deep(.quiz-statistics .distribution h3) {
  color: var(--elp-navy);
}

.quiz-panel :deep(.quiz-statistics .muted),
.quiz-panel :deep(.quiz-statistics .status) {
  color: var(--elp-muted);
}

.quiz-panel :deep(.quiz-statistics .error) {
  color: var(--elp-danger);
}

.quiz-panel :deep(.quiz-statistics .filters),
.quiz-panel :deep(.quiz-statistics .distribution),
.quiz-panel :deep(.quiz-statistics .learners) {
  border-color: var(--elp-border);
  border-radius: var(--elp-radius-sm);
  background: var(--elp-surface-soft);
}

.quiz-panel :deep(.quiz-statistics .filter-grid input),
.quiz-panel :deep(.quiz-statistics .filter-grid select) {
  border-color: var(--elp-border);
  border-radius: 10px;
  background: var(--elp-surface);
  color: var(--elp-text);
}

.quiz-panel :deep(.quiz-statistics .metric-card) {
  border-color: var(--elp-border);
  border-radius: var(--elp-radius-sm);
  background: var(--elp-surface);
  box-shadow: none;
}

.quiz-panel :deep(.quiz-statistics .metric-label),
.quiz-panel :deep(.quiz-statistics .metric-hint) {
  color: var(--elp-muted);
}

.quiz-panel :deep(.quiz-statistics .metric-value) {
  color: var(--elp-navy);
}

@media (max-width: 1000px) {
  .filter-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 760px) {
  .page-heading {
    flex-direction: column;
    align-items: flex-start;
  }

  .page-actions {
    width: 100%;
  }
}

@media (max-width: 680px) {
  .filter-panel,
  .state-panel,
  .overview-panel,
  .trend-panel,
  .quiz-panel :deep(.quiz-statistics) {
    padding: 16px;
  }

  .filter-grid {
    grid-template-columns: 1fr;
  }

  .filter-actions {
    justify-content: flex-start;
  }

  .sort-select {
    width: 100%;
  }
}
</style>
