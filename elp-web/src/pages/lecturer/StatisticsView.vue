<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import { describeManagementError, getEnabledCategories, listCourses } from '@/api/management/courses'
import type { CategoryData, CourseListData, CourseStatus } from '@/api/management/types'
import { getAdminCourseStatistics, type CourseStatisticsListData } from '@/api/statistics/admin'
import { getStatisticsOverview } from '@/api/statistics/overview'
import type { StatisticsOverviewData, StatisticsRange } from '@/api/statistics/types'
import LearningOverview from '@/components/statistics/LearningOverview.vue'
import { useSessionGuard } from '@/composables/useSessionGuard'
import { COURSE_STATUS_LABELS } from '@/constants/course'

const { handleSessionLost } = useSessionGuard()
const overview = ref<StatisticsOverviewData | null>(null)
const courses = ref<CourseStatisticsListData | null>(null)
const categories = ref<CategoryData[]>([])
const courseOptions = ref<Array<{ id: string; title: string }>>([])
const loading = ref(false)
const optionsLoading = ref(false)
const optionsError = ref('')
const errorMessage = ref('')
const statusText = ref('正在加载课程统计……')
const filters = reactive({
  range: '30d' as StatisticsRange,
  courseId: '',
  categoryId: '',
  keyword: '',
  sort: 'learnerCount' as 'learnerCount' | 'completedLearnerCount' | 'completedVideoCount' | 'averageRating',
})
const page = ref(1)
const pageSize = ref(20)

const statusLabels = COURSE_STATUS_LABELS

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
  statusText.value = '正在加载课程统计……'
  try {
    const baseQuery = {
      range: filters.range,
      courseId: filters.courseId || undefined,
      categoryId: filters.categoryId || undefined,
    }
    const [overviewData, coursesData] = await Promise.all([
      getStatisticsOverview(baseQuery),
      getAdminCourseStatistics({
        ...baseQuery,
        keyword: filters.keyword.trim() || undefined,
        sort: filters.sort,
        page: page.value,
        pageSize: pageSize.value,
      }),
    ])
    overview.value = overviewData
    courses.value = coursesData
    statusText.value =
      overviewData.dateRange.from === null
        ? `统计区间：全部时间至 ${overviewData.dateRange.to}`
        : `统计区间：${overviewData.dateRange.from} 至 ${overviewData.dateRange.to}`
  } catch (error) {
    if (await handleSessionLost(error, '/lecturer/statistics')) return
    errorMessage.value = error instanceof Error ? error.message : '课程统计加载失败'
    statusText.value = '课程统计加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

function applyFilters(): void {
  page.value = 1
  void loadStatistics()
}

function resetFilters(): void {
  filters.range = '30d'
  filters.courseId = ''
  filters.categoryId = ''
  filters.keyword = ''
  filters.sort = 'learnerCount'
  applyFilters()
}

function changePage(next: number): void {
  page.value = next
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
        <h1>课程统计</h1>
        <p class="muted">仅统计本人课程；展示学习人数、学习次数、完成人数与评分统计，不输出课程完成百分比。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadStatistics">刷新</el-button>
      </div>
    </header>

    <p class="sr-only" role="status" aria-live="polite">{{ statusText }}</p>

    <section class="ui-card" aria-labelledby="statistics-filter-title">
      <el-form class="ui-card-b ui-fbar" @submit.prevent="applyFilters">
        <h2 id="statistics-filter-title" class="sr-only">统计筛选</h2>
        <div class="ui-fi">
          统计范围
          <el-radio-group v-model="filters.range" @change="applyFilters">
            <el-radio-button value="30d">近 30 天</el-radio-button>
            <el-radio-button value="90d">近 90 天</el-radio-button>
            <el-radio-button value="all">全部时间</el-radio-button>
          </el-radio-group>
        </div>
        <div class="ui-fi">
          分类
          <el-select v-model="filters.categoryId" clearable placeholder="全部分类" style="width: 160px" @change="applyFilters">
            <el-option v-for="category in categories" :key="category.id" :label="category.name" :value="category.id" />
          </el-select>
        </div>
        <div class="ui-fi">
          课程
          <el-select v-model="filters.courseId" clearable placeholder="全部本人课程" style="width: 200px" @change="applyFilters">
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
      <el-button type="primary" plain :loading="loading" @click="loadStatistics">重新加载</el-button>
    </el-alert>

    <div v-if="loading && !overview" class="ui-card ui-card-b">
      <el-skeleton :rows="8" animated aria-label="正在加载课程统计" />
    </div>

    <template v-else-if="overview">
      <section class="ui-card" aria-labelledby="overview-title">
        <div class="ui-card-h">
          <h2 id="overview-title">本人课程学习概览</h2>
          <span class="ui-meta">数据范围：{{ overview.scope === 'OWN_COURSES' ? '本人课程' : '全部课程' }}</span>
        </div>
        <div class="ui-card-b">
          <LearningOverview :metrics="overview.metrics" :distribution="overview.learningStatusDistribution" />
        </div>
      </section>

      <section class="ui-card" aria-labelledby="course-stats-title">
        <div class="ui-card-h">
          <h2 id="course-stats-title">本人课程统计列表</h2>
          <span class="ui-meta">共 {{ courses?.total ?? 0 }} 门课程</span>
        </div>
        <div v-if="!courses || courses.items.length === 0" class="ui-empty">当前筛选范围内暂无课程统计数据。</div>
        <el-table v-else :data="courses.items" stripe>
          <el-table-column prop="courseTitle" label="课程名称" min-width="200" />
          <el-table-column prop="category.name" label="分类" min-width="110" />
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
        <div v-if="courses && courses.total > 0" class="ui-pager">
          <span class="ui-meta">第 {{ page }} / {{ Math.max(courses.totalPages, 1) }} 页</span>
          <div class="ui-pg">
            <button type="button" class="ui-btn sm" :disabled="loading || page <= 1" @click="changePage(page - 1)">上一页</button>
            <button type="button" class="ui-btn sm" :disabled="loading || page >= courses.totalPages" @click="changePage(page + 1)">下一页</button>
          </div>
        </div>
      </section>

      <section class="ui-card" aria-labelledby="comment-summary-title">
        <div class="ui-card-h">
          <h2 id="comment-summary-title">评价摘要</h2>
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
.statistics-page {
  min-width: 0;
}
</style>
