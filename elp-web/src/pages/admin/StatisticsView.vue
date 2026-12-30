<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import { getAdminCategories } from '@/api/admin/categories'
import { describeManagementError, listCourses } from '@/api/management/courses'
import type { CategoryData, CourseListData, CourseStatus } from '@/api/management/types'
import { getAdminCourseStatistics, type CourseStatisticsListData } from '@/api/statistics/admin'
import { getStatisticsOverview } from '@/api/statistics/overview'
import type { StatisticsOverviewData, StatisticsRange } from '@/api/statistics/types'
import LearningOverview from '@/components/statistics/LearningOverview.vue'
import LearningStatusDistribution from '@/components/statistics/LearningStatusDistribution.vue'
import { useSessionGuard } from '@/composables/useSessionGuard'
import { COURSE_STATUS_LABELS } from '@/constants/course'

const { handleSessionLost } = useSessionGuard()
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
  range: '30d' as StatisticsRange,
  courseId: '',
  categoryId: '',
  lecturerId: '',
  keyword: '',
})
const sort = ref<'learnerCount' | 'completedLearnerCount' | 'completedVideoCount' | 'averageRating'>('learnerCount')
const page = ref(1)
const pageSize = ref(20)
let overviewRequestGeneration = 0
let courseStatsRequestGeneration = 0

const statusLabels = COURSE_STATUS_LABELS

function commonQuery() {
  return {
    range: filters.range,
    courseId: filters.courseId || undefined,
    categoryId: filters.categoryId || undefined,
    lecturerId: filters.lecturerId || undefined,
  }
}

async function loadAllCourseOptions(): Promise<CourseListData['items']> {
  const items: CourseListData['items'] = []
  let current = 1
  let totalPages = 1
  do {
    const data = await listCourses({ page: current, pageSize: 100 })
    items.push(...data.items)
    totalPages = data.totalPages || Math.ceil(data.total / data.pageSize)
    current += 1
    if (data.items.length === 0) break
  } while (current <= totalPages)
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
  courseLoading.value = true
  courseError.value = ''
  try {
    const result = await getAdminCourseStatistics({
      ...commonQuery(),
      keyword: filters.keyword.trim() || undefined,
      sort: sort.value,
      page: page.value,
      pageSize: pageSize.value,
    })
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
    statusText.value =
      overviewData.dateRange.from === null
        ? `统计区间：全部时间至 ${overviewData.dateRange.to}`
        : `统计区间：${overviewData.dateRange.from} 至 ${overviewData.dateRange.to}`
    await loadCourseStats()
  } catch (error) {
    if (generation !== overviewRequestGeneration) return
    if (await handleSessionLost(error, '/admin/statistics')) return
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
    range: '30d' as StatisticsRange,
    courseId: '',
    categoryId: '',
    lecturerId: '',
    keyword: '',
  })
  sort.value = 'learnerCount'
  page.value = 1
  void loadAll()
}

function changePage(next: number): void {
  page.value = next
  void loadCourseStats()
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
        <h1>学习数据统计</h1>
        <p class="muted">全平台统一统计口径；展示学习人数、学习次数、完成人数、状态分布与课程统计，不输出课程完成百分比。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadAll">刷新</el-button>
      </div>
    </header>

    <p class="sr-only" role="status" aria-live="polite">{{ statusText }}</p>

    <section class="ui-card" aria-labelledby="admin-stats-filter">
      <el-form class="ui-card-b ui-fbar" @submit.prevent="applyFilters">
        <h2 id="admin-stats-filter" class="sr-only">统计筛选</h2>
        <div class="ui-fi">
          时间范围
          <el-radio-group v-model="filters.range" @change="applyFilters">
            <el-radio-button value="30d">近 30 天</el-radio-button>
            <el-radio-button value="90d">近 90 天</el-radio-button>
            <el-radio-button value="all">全部时间</el-radio-button>
          </el-radio-group>
        </div>
        <div class="ui-fi">
          分类
          <el-select v-model="filters.categoryId" clearable placeholder="全部分类" style="width: 150px" @change="applyFilters">
            <el-option v-for="category in categories" :key="category.id" :label="category.name" :value="category.id" />
          </el-select>
        </div>
        <div class="ui-fi">
          讲师
          <el-select v-model="filters.lecturerId" clearable placeholder="全部讲师" style="width: 150px" @change="applyFilters">
            <el-option v-for="lecturer in lecturerOptions" :key="lecturer.id" :label="lecturer.displayName" :value="lecturer.id" />
          </el-select>
        </div>
        <div class="ui-fi">
          课程
          <el-select v-model="filters.courseId" clearable placeholder="全部课程" style="width: 190px" @change="applyFilters">
            <el-option v-for="course in courseOptions" :key="course.id" :label="course.title" :value="course.id" />
          </el-select>
        </div>
        <el-input v-model="filters.keyword" placeholder="搜索课程标题" clearable style="width: 180px" />
        <el-button :disabled="loading" @click="resetFilters">重置</el-button>
        <el-button type="primary" native-type="submit" :loading="loading">筛选</el-button>
      </el-form>
      <el-alert
        v-if="optionsError"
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
      <el-button type="primary" plain :loading="loading" @click="loadAll">重新加载</el-button>
    </el-alert>

    <div v-if="loading && !overview" class="ui-card ui-card-b">
      <el-skeleton :rows="8" animated aria-label="正在加载管理员统计" />
    </div>

    <template v-else-if="overview">
      <section class="ui-card" aria-labelledby="admin-overview-title">
        <div class="ui-card-h">
          <h2 id="admin-overview-title">全平台学习概览</h2>
          <span class="ui-meta">数据范围：全部课程</span>
        </div>
        <div class="ui-card-b">
          <LearningOverview :metrics="overview.metrics" :distribution="overview.learningStatusDistribution" />
        </div>
      </section>

      <LearningStatusDistribution
        :distribution="overview.learningStatusDistribution"
        title="基础学习状态分布（按人数）"
      />

      <section class="ui-card" aria-labelledby="admin-course-stats-title">
        <div class="ui-card-h">
          <h2 id="admin-course-stats-title">课程统计明细</h2>
          <div class="ui-ops">
            <span class="ui-meta">排序</span>
            <el-select v-model="sort" style="width: 150px" @change="applyFilters">
              <el-option label="按学习人数" value="learnerCount" />
              <el-option label="按完成人数" value="completedLearnerCount" />
              <el-option label="按完成视频数" value="completedVideoCount" />
              <el-option label="按平均评分" value="averageRating" />
            </el-select>
          </div>
        </div>

        <el-alert
          v-if="courseError"
          type="error"
          :closable="false"
          show-icon
          title="课程统计加载失败"
          :description="courseError"
        />
        <div v-else-if="courseLoading && !courseStats" class="ui-card-b">
          <el-skeleton :rows="5" animated />
        </div>
        <div v-else-if="!courseStats || courseStats.items.length === 0" class="ui-empty">
          当前筛选条件下暂无课程统计数据。
        </div>
        <el-table v-else :data="courseStats.items" v-loading="courseLoading" stripe>
          <el-table-column prop="courseTitle" label="课程名称" min-width="200" />
          <el-table-column prop="category.name" label="分类" min-width="110" />
          <el-table-column prop="lecturer.displayName" label="讲师" min-width="110" />
          <el-table-column label="状态" width="100">
            <template #default="{ row }">
              <el-tag size="small" :type="row.status === 'PUBLISHED' ? 'success' : 'info'">
                {{ statusLabels[row.status as CourseStatus] ?? row.status }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="learnerCount" label="学习人数" min-width="100" />
          <el-table-column prop="learningSessionCount" label="学习次数" min-width="100" />
          <el-table-column prop="inProgressLearnerCount" label="学习中人数" min-width="110" />
          <el-table-column prop="completedLearnerCount" label="完成人数" min-width="100" />
          <el-table-column prop="completedVideoCount" label="已完成视频数" min-width="120" />
          <el-table-column prop="ratingCount" label="评分数" min-width="90" />
          <el-table-column label="平均评分" min-width="100">
            <template #default="{ row }">{{ row.averageRating === null ? '暂无' : row.averageRating.toFixed(1) }}</template>
          </el-table-column>
        </el-table>

        <div v-if="courseStats && courseStats.total > 0" class="ui-pager">
          <span class="ui-meta">共 {{ courseStats.total }} 门课程 · 第 {{ page }} / {{ Math.max(courseStats.totalPages, 1) }} 页</span>
          <div class="ui-pg">
            <button type="button" class="ui-btn sm" :disabled="courseLoading || page <= 1" @click="changePage(page - 1)">上一页</button>
            <button type="button" class="ui-btn sm" :disabled="courseLoading || page >= courseStats.totalPages" @click="changePage(page + 1)">下一页</button>
          </div>
        </div>
      </section>

      <section class="ui-card" aria-labelledby="admin-comment-summary">
        <div class="ui-card-h">
          <h2 id="admin-comment-summary">评价统计摘要</h2>
        </div>
        <div class="ui-card-b">
          <p class="ui-meta">
            公开评价 {{ overview.commentSummary.visibleCount }} 条；已隐藏评价 {{ overview.commentSummary.hiddenCount }} 条（隐藏评价仅管理端可见且不计入平均评分）。
          </p>
        </div>
      </section>
    </template>
  </main>
</template>

<style scoped>
.admin-statistics {
  min-width: 0;
}
</style>
