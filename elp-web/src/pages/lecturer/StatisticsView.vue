<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { getEnabledCategories, listCourses } from '@/api/management/courses'
import type { CategoryData } from '@/api/management/types'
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

async function loadOptions(): Promise<void> {
  const [categoryData, courseData] = await Promise.all([
    getEnabledCategories(),
    listCourses({ pageSize: 100 }),
  ])
  categories.value = categoryData
  courseOptions.value = courseData.items.map((item) => ({ id: item.courseId, title: item.courseTitle }))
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
  void loadOptions().catch(() => undefined)
  void loadStatistics()
})
</script>

<template>
  <main class="page-stack">
    <div class="page-heading">
      <div>
        <h1>讲师统计</h1>
        <p class="muted">仅统计本人课程；数量口径与管理员工作台一致，不展示完成百分比。</p>
      </div>
      <el-button :loading="loading" @click="loadStatistics">刷新</el-button>
    </div>

    <el-card class="filter-card">
      <el-form label-position="top" @submit.prevent="applyFilters">
        <div class="filter-grid">
          <el-form-item label="开始日期"><el-input v-model="filters.dateFrom" type="date" /></el-form-item>
          <el-form-item label="结束日期"><el-input v-model="filters.dateTo" type="date" /></el-form-item>
          <el-form-item label="课程">
            <el-select v-model="filters.courseId" clearable placeholder="全部本人课程" class="full-width">
              <el-option v-for="course in courseOptions" :key="course.id" :label="course.title" :value="course.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="分类">
            <el-select v-model="filters.categoryId" clearable placeholder="全部分类" class="full-width">
              <el-option v-for="category in categories" :key="category.id" :label="category.name" :value="category.id" />
            </el-select>
          </el-form-item>
        </div>
        <div class="filter-actions">
          <el-button type="primary" native-type="submit" :loading="loading">应用筛选</el-button>
          <el-button :disabled="loading" @click="resetFilters">重置</el-button>
        </div>
      </el-form>
    </el-card>

    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert v-if="errorMessage" type="error" :closable="false" show-icon title="统计加载失败" :description="errorMessage" />
    <el-skeleton v-if="loading && !overview" :rows="8" animated />

    <template v-else-if="overview">
      <LearningOverview :metrics="overview.metrics" :distribution="overview.learningStatusDistribution" />
      <p class="scope">数据范围：{{ overview.scope === 'OWN_COURSES' ? '本人课程' : '全部课程' }}</p>
      <TrendTable :items="trends?.items ?? []" :loading="loading" />

      <el-card>
        <template #header>课程排行</template>
        <el-empty v-if="overview.courseRankings.length === 0" description="当前区间暂无课程排行" />
        <el-table v-else :data="overview.courseRankings" stripe>
          <el-table-column prop="courseTitle" label="课程" min-width="180" />
          <el-table-column prop="lecturer.displayName" label="讲师" min-width="120" />
          <el-table-column prop="learnerCount" label="学习人数" min-width="110" />
          <el-table-column prop="inProgressLearnerCount" label="学习中人数" min-width="120" />
          <el-table-column prop="completedLearnerCount" label="已完成人数" min-width="120" />
          <el-table-column prop="completedVideoCount" label="完成视频数" min-width="120" />
          <el-table-column prop="reviewCount" label="公开评价数" min-width="120" />
          <el-table-column label="平均评分" min-width="110">
            <template #default="{ row }">{{ row.averageRating === null ? '暂无' : row.averageRating.toFixed(1) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="120" fixed="right">
            <template #default="{ row }"><el-button link type="primary" @click="openLearners(row.courseId, row.courseTitle)">学员明细</el-button></template>
          </el-table-column>
        </el-table>
      </el-card>

      <el-card>
        <template #header>课程完成人数对比</template>
        <el-empty v-if="overview.completedCourseComparison.length === 0" description="当前区间暂无完成对比" />
        <el-table v-else :data="overview.completedCourseComparison" stripe>
          <el-table-column prop="courseTitle" label="课程" min-width="220" />
          <el-table-column prop="completedLearnerCount" label="当前区间完成人数" min-width="170" />
          <el-table-column prop="previousCompletedLearnerCount" label="上一等长区间完成人数" min-width="190" />
        </el-table>
      </el-card>

      <el-card>
        <template #header>评价摘要</template>
        <p>公开评价 {{ overview.reviewSummary.visibleCount }} 条；隐藏评价 {{ overview.reviewSummary.hiddenCount }} 条不进入公开评分聚合。</p>
      </el-card>
    </template>

    <QuizStatisticsPanel scope="OWN_COURSES" :course-options="courseOptions" />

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
.page-stack { display: grid; gap: 18px; max-width: 1360px; margin: 0 auto; padding: 24px 18px; }
.page-heading, .filter-actions { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }
.page-heading h1 { margin: 0; }
.muted, .status, .scope { margin: 0; color: #6b7280; font-size: 13px; }
.filter-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 0 16px; }
.full-width { width: 100%; }
@media (max-width: 1000px) { .filter-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
