<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { getCourseCatalog, getCourseCategories } from '@/api/courses/catalog'
import type { CategorySummary, CourseListData, CourseSort } from '@/api/courses/types'
import { describeManagementError } from '@/api/management/courses'
import CourseCard from '@/components/course/CourseCard.vue'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const categories = ref<CategorySummary[]>([])
const courses = ref<CourseListData | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载课程中心……')
const filters = reactive({
  keyword: '',
  categoryId: '',
  sort: 'latest' as CourseSort,
})
const page = ref(1)
const pageSize = ref(20)

async function loadCourses(): Promise<void> {
  if (loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载课程中心……'
  try {
    courses.value = await getCourseCatalog({
      keyword: filters.keyword || undefined,
      categoryId: filters.categoryId || undefined,
      sort: filters.sort,
      page: page.value,
      pageSize: pageSize.value,
    })
    statusText.value = `共 ${courses.value.total} 门课程。`
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/courses'))
      return
    }
    errorMessage.value = describeManagementError(error).message
    statusText.value = '课程中心加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

async function loadCategories(): Promise<void> {
  try {
    categories.value = await getCourseCategories()
  } catch (error) {
    errorMessage.value = describeManagementError(error).message
  }
}

function applyFilters(): void {
  page.value = 1
  void loadCourses()
}

function changePage(value: number): void {
  page.value = value
  void loadCourses()
}

function startLearning(courseId: string): void {
  void router.push(`/courses/${courseId}/learn`)
}

function openDetail(courseId: string): void {
  void router.push(`/courses/${courseId}`)
}

onMounted(() => {
  void loadCategories()
  void loadCourses()
})
</script>

<template>
  <main class="page-stack course-center">
    <div class="page-heading">
      <div>
        <h1>课程中心</h1>
        <p class="muted">仅展示已发布课程；讲师访客按普通学员能力访问。</p>
      </div>
    </div>

    <el-card class="filter-card">
      <el-form label-position="top" @submit.prevent="applyFilters">
        <div class="filter-grid">
          <el-form-item label="关键词">
            <el-input v-model="filters.keyword" name="keyword" placeholder="课程标题或简介" clearable />
          </el-form-item>
          <el-form-item label="分类">
            <el-select v-model="filters.categoryId" name="categoryId" placeholder="全部分类" clearable class="full-width">
              <el-option v-for="category in categories" :key="category.id" :label="category.name" :value="category.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="排序">
            <el-select v-model="filters.sort" name="sort" class="full-width">
              <el-option label="最新发布" value="latest" />
              <el-option label="最近学习" value="recentlyLearned" />
              <el-option label="评分" value="rating" />
            </el-select>
          </el-form-item>
        </div>
        <el-button type="primary" native-type="submit" :loading="loading">筛选</el-button>
      </el-form>
    </el-card>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="课程中心加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadCourses">重新加载</el-button>
    </el-alert>

    <div v-if="loading" class="state">正在加载课程……</div>
    <div v-else-if="courses && courses.items.length === 0" class="state">没有符合条件的课程。</div>
    <CourseCard
      v-for="course in courses?.items ?? []"
      :key="course.id"
      :course="course"
      @action="startLearning"
      @detail="openDetail"
    />

    <el-pagination
      v-if="courses && courses.total > 0"
      :current-page="page"
      :page-size="pageSize"
      :total="courses.total"
      layout="prev, pager, next, total"
      @current-change="changePage"
    />
  </main>
</template>

<style scoped>
.page-stack {
  display: grid;
  gap: 18px;
  max-width: 1200px;
  margin: 0 auto;
  padding: 24px 18px;
}

.page-heading h1 {
  margin: 0;
}

.muted,
.page-status,
.state {
  margin: 6px 0 0;
  color: #6b7280;
  font-size: 14px;
}

.page-status {
  min-height: 22px;
}

.filter-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0 16px;
}

.full-width {
  width: 100%;
}

.state {
  padding: 32px;
  border: 1px dashed #d1d5db;
  border-radius: 8px;
  text-align: center;
}

@media (max-width: 900px) {
  .filter-grid {
    grid-template-columns: 1fr;
  }
}
</style>
