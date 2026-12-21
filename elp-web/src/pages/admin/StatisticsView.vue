<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { getAdminCategories } from '@/api/admin/categories'
import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { describeManagementError, listCourses } from '@/api/management/courses'
import type { CategoryData, CourseListData } from '@/api/management/types'
import { getStatisticsOverview } from '@/api/statistics/overview'
import type { StatisticsOverviewData } from '@/api/statistics/types'
import { getAdminCourseStatistics } from '@/api/statistics/admin'
import type { CourseStatisticsListData } from '@/api/statistics/admin'
import LearningOverview from '@/components/statistics/LearningOverview.vue'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const overview = ref<StatisticsOverviewData | null>(null)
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
  let currentPage = 1
  let totalPages = 1
  do {
    const data = await listCourses({ page: currentPage, pageSize: 100 })
    items.push(...data.items)
    totalPages = data.totalPages || Math.ceil(data.total / data.pageSize)
    currentPage += 1
    if (data.items.length === 0) break
  } while (currentPage <= totalPages)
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
    const overviewData = await getStatisticsOverview(commonQuery())
    if (generation !== overviewRequestGeneration) return
    overview.value = overviewData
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

onMounted(() => {
  void loadOptions()
  void loadAll()
})
</script>

<template>
  <main class="page-stack admin-statistics">
    <header class="page-heading">
      <div class="page-heading-copy">
        <h1>学习统计</h1>
        <p class="muted">管理员查看全量课程学习人数、学习次数与完成人数；不展示完成百分比。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadAll">刷新</el-button>
      </div>
    </header>

    <section class="ui-card filter-panel" aria-labelledby="statistics-filter-title">
      <h2 id="statistics-filter-title" class="sr-only">统计筛选</h2>
      <el-form label-position="left" @submit.prevent="applyFilters">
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

      <section class="table-panel course-statistics-panel" aria-labelledby="course-statistics-title">
        <div class="table-toolbar">
          <div class="panel-heading table-heading">
            <div>
              <h2 id="course-statistics-title">课程统计与排行</h2>
              <p>按当前筛选区间汇总课程学习人数、完成人数与公开平均评分。</p>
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
          </el-table>
        </div>
        <div v-if="courseStats && courseStats.total > 0" class="table-footer table-pagination">
          <el-pagination
            :current-page="page" :page-size="pageSize" :total="courseStats.total"
            layout="prev, pager, next, total" @current-change="page = $event; loadCourseStats()"
          />
        </div>
      </section>
    </template>
  </main>
</template>

<style scoped>
.admin-statistics { min-width: 0; }
.page-status { min-height: 20px; margin: 0; color: var(--elp-muted); font-size: 13px; }
.filter-panel { padding: 16px 20px; }
.state-panel, .overview-panel { padding: 20px; }
.filter-panel :deep(.el-form) { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
.filter-grid { display: flex; flex: 1 1 auto; flex-wrap: wrap; gap: 10px; min-width: 0; }
.filter-grid :deep(.el-form-item) { min-width: 0; margin: 0; }
.filter-grid :deep(.el-input), .filter-grid :deep(.el-select) { width: 160px; }
.filter-grid :deep(.el-input__wrapper), .filter-grid :deep(.el-select__wrapper) { min-height: 32px; }
.filter-actions { display: flex; flex: 0 0 auto; flex-wrap: wrap; gap: 10px; margin-left: auto; }
.options-error { margin-top: 16px; }
.full-width { width: 160px; }
.overview-panel { padding: 0; }
.overview-panel :deep(.learning-overview) { padding: 16px 20px; }
.table-heading { margin-bottom: 0; }
.sort-select { width: 200px; max-width: 100%; }
.panel-message, .table-skeleton { padding: 20px; }
.page-empty--inset { margin: 20px; border: 0; background: var(--elp-surface-soft); }
.table-scroll { width: 100%; min-width: 0; overflow-x: auto; }
.table-pagination :deep(.el-pagination) { flex-wrap: wrap; justify-content: flex-end; gap: 8px 4px; }
</style>
