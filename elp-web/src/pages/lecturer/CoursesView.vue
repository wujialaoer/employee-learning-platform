<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import {
  describeManagementError,
  getEnabledCategories,
  listCourses,
} from '@/api/management/courses'
import type {
  CategoryData,
  CourseListData,
  CourseStatus,
} from '@/api/management/types'
import CourseList from '@/components/course/CourseList.vue'
import PermissionGate from '@/components/common/PermissionGate.vue'
import { PERMISSIONS } from '@/router/modules/permissions'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const categories = ref<CategoryData[]>([])
const courses = ref<CourseListData | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载课程列表……')
const filters = reactive({
  keyword: '',
  categoryId: '',
  status: '' as CourseStatus | '',
  submittedFrom: '',
  submittedTo: '',
  lecturerId: '',
})
const page = ref(1)
const pageSize = ref(20)

const statusOptions: Array<{ value: CourseStatus; label: string }> = [
  { value: 'DRAFT', label: '草稿' },
  { value: 'PENDING_REVIEW', label: '待审核' },
  { value: 'PUBLISHED', label: '已发布' },
  { value: 'REJECTED', label: '已驳回' },
  { value: 'OFFLINE', label: '已下架' },
]

async function loadCourses(): Promise<void> {
  if (loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载课程列表……'
  try {
    courses.value = await listCourses({
      keyword: filters.keyword || undefined,
      categoryId: filters.categoryId || undefined,
      status: filters.status || undefined,
      submittedFrom: filters.submittedFrom || undefined,
      submittedTo: filters.submittedTo || undefined,
      lecturerId: userStore.hasPermission(PERMISSIONS.courseManageAll)
        ? filters.lecturerId || undefined
        : undefined,
      page: page.value,
      pageSize: pageSize.value,
    })
    statusText.value = `共 ${courses.value.total} 门课程。`
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/lecturer/courses'))
      return
    }
    errorMessage.value = describeManagementError(error).message
    statusText.value = '课程列表加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

async function loadCategories(): Promise<void> {
  try {
    categories.value = await getEnabledCategories()
  } catch (error) {
    errorMessage.value = describeManagementError(error).message
  }
}

function applyFilters(): void {
  page.value = 1
  void loadCourses()
}

function resetFilters(): void {
  filters.keyword = ''
  filters.categoryId = ''
  filters.status = ''
  filters.submittedFrom = ''
  filters.submittedTo = ''
  filters.lecturerId = ''
  page.value = 1
  void loadCourses()
}

function changePage(value: number): void {
  page.value = value
  void loadCourses()
}

function goCreate(): void {
  void router.push('/lecturer/courses/new')
}

function goEdit(courseId: string): void {
  void router.push(`/lecturer/courses/${courseId}/edit`)
}

function goPreview(courseId: string): void {
  void router.push(`/lecturer/courses/${courseId}/preview`)
}

onMounted(() => {
  void loadCategories()
  void loadCourses()
})
</script>

<template>
  <main class="page-stack courses-page">
    <div class="page-heading">
      <div>
        <h1>我的课程</h1>
        <p class="muted">讲师仅显示本人课程；管理员可按讲师筛选全部课程。</p>
      </div>
      <PermissionGate :permission="PERMISSIONS.courseCreate">
        <el-button type="primary" @click="goCreate">创建课程</el-button>
      </PermissionGate>
    </div>

    <el-card class="filter-card">
      <el-form label-position="top" @submit.prevent="applyFilters">
        <div class="filter-grid">
          <el-form-item label="关键词">
            <el-input v-model="filters.keyword" name="keyword" placeholder="课程标题" clearable />
          </el-form-item>
          <el-form-item label="分类">
            <el-select v-model="filters.categoryId" name="categoryId" placeholder="全部分类" clearable class="full-width">
              <el-option v-for="category in categories" :key="category.id" :label="category.name" :value="category.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="状态">
            <el-select v-model="filters.status" name="status" placeholder="全部状态" clearable class="full-width">
              <el-option v-for="option in statusOptions" :key="option.value" :label="option.label" :value="option.value" />
            </el-select>
          </el-form-item>
          <el-form-item label="提交开始日期">
            <el-input v-model="filters.submittedFrom" name="submittedFrom" type="date" />
          </el-form-item>
          <el-form-item label="提交结束日期">
            <el-input v-model="filters.submittedTo" name="submittedTo" type="date" />
          </el-form-item>
          <el-form-item v-if="userStore.hasPermission(PERMISSIONS.courseManageAll)" label="讲师账号 ID">
            <el-input v-model="filters.lecturerId" name="lecturerId" placeholder="可选" />
          </el-form-item>
        </div>
        <div class="filter-actions">
          <el-button type="primary" native-type="submit" :loading="loading">筛选</el-button>
          <el-button @click="resetFilters">重置</el-button>
        </div>
      </el-form>
    </el-card>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="课程列表加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadCourses">重新加载</el-button>
    </el-alert>

    <CourseList
      :items="courses?.items ?? []"
      :loading="loading"
      :can-create="userStore.hasPermission(PERMISSIONS.courseCreate)"
      empty-text="没有符合条件的课程。"
      @create="goCreate"
      @edit="goEdit"
      @preview="goPreview"
    />

    <el-pagination
      v-if="courses && courses.total > 0"
      class="pagination"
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

.page-heading,
.filter-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.page-heading h1 {
  margin: 0;
}

.muted,
.page-status {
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

.filter-actions {
  justify-content: flex-start;
}

.full-width {
  width: 100%;
}

.pagination {
  justify-self: end;
}

@media (max-width: 900px) {
  .filter-grid {
    grid-template-columns: 1fr;
  }
}
</style>
