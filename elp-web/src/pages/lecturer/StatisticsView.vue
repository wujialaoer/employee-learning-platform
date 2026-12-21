<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { describeManagementError, getEnabledCategories, listCourses } from '@/api/management/courses'
import type { CategoryData, CourseListData } from '@/api/management/types'
import { getStatisticsOverview } from '@/api/statistics/overview'
import type { StatisticsOverviewData } from '@/api/statistics/types'
import LearningOverview from '@/components/statistics/LearningOverview.vue'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const overview = ref<StatisticsOverviewData | null>(null)
const categories = ref<CategoryData[]>([])
const courseOptions = ref<Array<{ id: string; title: string }>>([])
const loading = ref(false)
const optionsLoading = ref(false)
const optionsError = ref('')
const errorMessage = ref('')
const statusText = ref('正在加载讲师统计……')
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
    const overviewData = await getStatisticsOverview(query)
    overview.value = overviewData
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

onMounted(() => {
  void loadOptions()
  void loadStatistics()
})
</script>

<template>
  <main class="page-stack statistics-page">
    <header class="page-heading">
      <div class="page-heading-copy">
        <h1>讲师统计</h1>
        <p class="muted">仅统计本人课程的学习人数、学习次数与完成人数；不展示完成百分比。</p>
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
      <section class="overview-section surface-panel" aria-labelledby="overview-title">
        <div class="panel-heading">
          <div>
            <h2 id="overview-title">学习概览</h2>
            <p>当前筛选范围内的学习人数、视频与公开评分数量。</p>
          </div>
          <p class="scope">数据范围：{{ overview.scope === 'OWN_COURSES' ? '本人课程' : '全部课程' }}</p>
        </div>
        <LearningOverview :metrics="overview.metrics" :distribution="overview.learningStatusDistribution" />
      </section>

      <section class="table-panel" aria-labelledby="course-ranking-title">
        <div class="table-toolbar">
          <div class="panel-heading">
            <div>
              <h2 id="course-ranking-title">课程统计</h2>
              <p>对比本人各课程的学习人数、完成人数与公开平均评分。</p>
            </div>
          </div>
        </div>
        <div v-if="overview.courseRankings.length === 0" class="page-empty table-empty">
          <strong>当前区间暂无课程统计</strong>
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
        </el-table>
      </section>

      <section class="surface-panel comment-summary-panel" aria-labelledby="comment-summary-title">
        <div class="panel-heading">
          <div>
            <h2 id="comment-summary-title">评价摘要</h2>
          </div>
        </div>
        <p>公开评价 {{ overview.commentSummary.visibleCount }} 条；隐藏评价 {{ overview.commentSummary.hiddenCount }} 条仅管理端可见，不进入公开列表且暂不计入平均评分，恢复后重新计入。</p>
      </section>
    </template>
  </main>
</template>

<style scoped>
.statistics-page { min-width: 0; }
.page-status, .scope { margin: 0; color: var(--elp-muted); font-size: 13px; }
.page-status { min-height: 20px; }
.statistics-filter-panel, .filter-toolbar { min-width: 0; }
.filter-toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
.toolbar-heading { flex: 0 0 auto; min-width: 0; }
.toolbar-heading h2 { margin: 0; color: var(--elp-text); font-size: 14px; font-weight: 600; }
.toolbar-heading p { margin: 4px 0 0; color: var(--elp-muted); font-size: 12px; line-height: 1.5; }
.filter-grid { display: flex; flex: 1 1 auto; flex-wrap: wrap; gap: 10px; min-width: 0; }
.filter-toolbar :deep(.el-form-item) { min-width: 0; margin: 0; }
.filter-toolbar :deep(.el-input), .filter-toolbar :deep(.el-select) { width: 160px; }
.filter-toolbar :deep(.el-input__wrapper), .filter-toolbar :deep(.el-select__wrapper) { min-height: 32px; }
.full-width { width: 100%; }
.filter-actions { display: flex; flex: 0 0 auto; flex-wrap: wrap; gap: 8px; }
.options-error { margin: 16px 20px; }
.skeleton-panel { min-width: 0; padding: 22px; }
.comment-summary-panel { min-width: 0; overflow: hidden; }
.comment-summary-panel p { margin: 0; padding: 16px 20px; color: var(--elp-text); font-size: 13px; line-height: 1.7; }
.overview-section { min-width: 0; overflow: hidden; }
.overview-section .panel-heading { margin: 0; }
.overview-section :deep(.learning-overview) { gap: 20px; padding: 16px 20px; }
.overview-section :deep(.metric-grid) { grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; }
.table-empty { border: 0; border-radius: 0; box-shadow: none; }
</style>
