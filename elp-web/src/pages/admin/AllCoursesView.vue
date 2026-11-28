<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { getAdminCategories } from '@/api/admin/categories'
import { changeCourseStatus } from '@/api/admin/course-status'
import { ApiError } from '@/api/client'
import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { listCourses, newIdempotencyKey } from '@/api/management/courses'
import type { CategoryData, CourseListData, CourseStatus, ManagementCourseItem } from '@/api/management/types'
import CourseCoverImage from '@/components/course/CourseCoverImage.vue'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const courses = ref<CourseListData | null>(null)
const categories = ref<CategoryData[]>([])
const loading = ref(false)
const submitting = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载全部课程……')
const filters = reactive({
  keyword: '',
  lecturerId: '',
  categoryId: '',
  status: '' as CourseStatus | '',
  submittedFrom: '',
  submittedTo: '',
})
const page = ref(1)
const pageSize = ref(20)
const offlineTarget = ref<ManagementCourseItem | null>(null)
const offlineKey = ref('')
const offlineReason = ref('')
const offlineConfirmed = ref(false)
const offlineError = ref('')
const statusOptions: Array<{ value: CourseStatus; label: string }> = [
  { value: 'DRAFT', label: '草稿' },
  { value: 'PENDING_REVIEW', label: '待审核' },
  { value: 'PUBLISHED', label: '已发布' },
  { value: 'REJECTED', label: '已驳回' },
  { value: 'OFFLINE', label: '已下架' },
]
const statusLabels: Record<CourseStatus, string> = {
  DRAFT: '草稿', PENDING_REVIEW: '待审核', PUBLISHED: '已发布', REJECTED: '已驳回', OFFLINE: '已下架',
}
const statusTagTypes: Record<CourseStatus, 'info' | 'warning' | 'success' | 'danger'> = {
  DRAFT: 'info', PENDING_REVIEW: 'warning', PUBLISHED: 'success', REJECTED: 'danger', OFFLINE: 'info',
}

async function loadCourses(preserveFeedback = false): Promise<void> {
  if (loading.value) return
  loading.value = true
  if (!preserveFeedback) {
    errorMessage.value = ''
    statusText.value = '正在加载全部课程……'
  }
  try {
    courses.value = await listCourses({
      keyword: filters.keyword || undefined,
      lecturerId: filters.lecturerId || undefined,
      categoryId: filters.categoryId || undefined,
      status: filters.status || undefined,
      submittedFrom: filters.submittedFrom || undefined,
      submittedTo: filters.submittedTo || undefined,
      page: page.value,
      pageSize: pageSize.value,
    })
    if (!preserveFeedback) statusText.value = `共 ${courses.value.total} 门课程。`
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/admin/courses'))
      return
    }
    errorMessage.value = error instanceof Error ? error.message : '课程加载失败'
    statusText.value = '课程加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

async function loadCategories(): Promise<void> {
  try {
    categories.value = await getAdminCategories()
  } catch {
    categories.value = []
  }
}

function applyFilters(): void {
  page.value = 1
  void loadCourses()
}

function resetFilters(): void {
  Object.assign(filters, { keyword: '', lecturerId: '', categoryId: '', status: '', submittedFrom: '', submittedTo: '' })
  page.value = 1
  void loadCourses()
}

function openOffline(course: ManagementCourseItem): void {
  offlineTarget.value = course
  offlineKey.value = newIdempotencyKey()
  offlineReason.value = ''
  offlineConfirmed.value = false
  offlineError.value = ''
}

async function confirmOffline(): Promise<void> {
  const target = offlineTarget.value
  if (!target || submitting.value) return
  if (!offlineConfirmed.value) {
    offlineError.value = '请确认下架操作。'
    return
  }
  submitting.value = true
  offlineError.value = ''
  try {
    await changeCourseStatus(
      target.courseId,
      { action: 'OFFLINE', reason: offlineReason.value.trim(), version: target.version },
      offlineKey.value,
    )
    offlineTarget.value = null
    statusText.value = '课程已下架，学员端不可见。'
    await loadCourses(true)
  } catch (error) {
    offlineTarget.value = null
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/admin/courses'))
      return
    }
    if (error instanceof ApiError && (error.code === 'VERSION_CONFLICT' || error.code === 'INVALID_STATE_TRANSITION')) {
      statusText.value = '课程版本或状态已变化，已刷新列表，请重新确认。'
    } else {
      errorMessage.value = error instanceof Error ? error.message : '下架失败'
      statusText.value = '下架失败，请重试。'
    }
    await loadCourses(true)
  } finally {
    submitting.value = false
  }
}

function formatTime(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
  }).format(date)
}

onMounted(() => {
  void loadCategories()
  void loadCourses()
})
</script>

<template>
  <main class="page-stack">
    <div class="page-heading">
      <div>
        <h1>全部课程</h1>
        <p class="muted">管理员可预览、编辑、审核与下架课程；下架后修改必须重新审核。</p>
      </div>
      <nav class="nav-links" aria-label="管理入口">
        <el-button @click="router.push('/admin/categories')">分类管理</el-button>
        <el-button @click="router.push('/admin/reviews')">评价管理</el-button>
        <el-button @click="router.push('/admin/dashboard')">工作台</el-button>
      </nav>
    </div>

    <el-card class="filter-card">
      <el-form label-position="top" @submit.prevent="applyFilters">
        <div class="filter-grid">
          <el-form-item label="课程名称"><el-input v-model="filters.keyword" name="keyword" clearable /></el-form-item>
          <el-form-item label="讲师账号 ID"><el-input v-model="filters.lecturerId" name="lecturerId" clearable /></el-form-item>
          <el-form-item label="分类">
            <el-select v-model="filters.categoryId" class="full-width" clearable placeholder="全部分类">
              <el-option v-for="category in categories" :key="category.id" :label="category.name" :value="category.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="状态">
            <el-select v-model="filters.status" class="full-width" clearable placeholder="全部状态">
              <el-option v-for="option in statusOptions" :key="option.value" :label="option.label" :value="option.value" />
            </el-select>
          </el-form-item>
          <el-form-item label="提交开始日期"><el-input v-model="filters.submittedFrom" type="date" /></el-form-item>
          <el-form-item label="提交结束日期"><el-input v-model="filters.submittedTo" type="date" /></el-form-item>
        </div>
        <div class="filter-actions">
          <el-button type="primary" native-type="submit" :loading="loading">筛选</el-button>
          <el-button :disabled="loading" @click="resetFilters">重置</el-button>
        </div>
      </el-form>
    </el-card>

    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert v-if="errorMessage" type="error" :closable="false" show-icon title="课程加载失败" :description="errorMessage" />
    <div v-if="loading" class="state">正在加载全部课程……</div>
    <el-empty v-else-if="courses && courses.items.length === 0" description="暂无符合条件的课程" />
    <el-table v-else-if="courses" :data="courses.items" stripe>
      <el-table-column label="课程" min-width="240">
        <template #default="{ row }">
          <div class="course-cell">
            <CourseCoverImage :cover="row.cover" :alt="`${row.courseTitle} 封面`" />
            <div><strong>{{ row.courseTitle }}</strong><span class="muted">版本 {{ row.version }}</span></div>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="lecturer.displayName" label="讲师" min-width="120" />
      <el-table-column prop="category.name" label="分类" min-width="120" />
      <el-table-column label="状态" width="110">
        <template #default="{ row }"><el-tag :type="statusTagTypes[row.status]" size="small">{{ statusLabels[row.status] }}</el-tag></template>
      </el-table-column>
      <el-table-column label="更新时间" min-width="170"><template #default="{ row }">{{ formatTime(row.updatedAt) }}</template></el-table-column>
      <el-table-column label="操作" min-width="300" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="router.push(`/lecturer/courses/${row.courseId}/preview`)">预览</el-button>
          <el-button v-if="row.capabilities.canEdit" link type="primary" @click="router.push(`/lecturer/courses/${row.courseId}/edit`)">编辑</el-button>
          <el-button v-if="row.status !== 'DRAFT'" link type="primary" @click="router.push(`/admin/courses/${row.courseId}/audit`)">审核详情</el-button>
          <el-button v-if="row.status === 'PUBLISHED'" link type="danger" :disabled="submitting" @click="openOffline(row)">下架</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination
      v-if="courses && courses.total > 0"
      :current-page="page" :page-size="pageSize" :total="courses.total"
      layout="prev, pager, next, total" @current-change="page = $event; loadCourses()"
    />

    <div v-if="offlineTarget" class="dialog-backdrop">
      <section class="confirm-dialog" role="dialog" aria-modal="true" aria-labelledby="offline-title">
        <h2 id="offline-title">确认下架课程</h2>
        <p>{{ offlineTarget.courseTitle }}（版本 {{ offlineTarget.version }}）下架后将立即对学员隐藏，历史学习记录保留。</p>
        <el-input v-model="offlineReason" type="textarea" :rows="3" maxlength="1000" placeholder="下架原因（可选）" />
        <el-checkbox v-model="offlineConfirmed">我已确认下架影响。</el-checkbox>
        <p v-if="offlineError" class="error" role="alert">{{ offlineError }}</p>
        <div class="dialog-actions">
          <el-button :disabled="submitting" @click="offlineTarget = null">取消</el-button>
          <el-button type="danger" :loading="submitting" @click="confirmOffline">确认下架</el-button>
        </div>
      </section>
    </div>
  </main>
</template>

<style scoped>
.page-stack { display: grid; gap: 18px; max-width: 1440px; margin: 0 auto; padding: 24px 18px; }
.page-heading, .filter-actions, .nav-links { display: flex; flex-wrap: wrap; align-items: center; gap: 12px; }
.page-heading { justify-content: space-between; }
.page-heading h1 { margin: 0; }
.muted, .status { margin: 0; color: #6b7280; font-size: 13px; }
.filter-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0 16px; }
.full-width { width: 100%; }
.state { padding: 28px; border: 1px dashed #d1d5db; border-radius: 8px; text-align: center; }
.course-cell { display: flex; align-items: center; gap: 12px; }
.course-cell :deep(.cover-image) { width: 88px; height: 50px; min-height: 50px; flex: 0 0 88px; }
.course-cell span { display: block; margin-top: 4px; }
.dialog-backdrop { position: fixed; inset: 0; z-index: 2000; display: grid; place-items: center; padding: 20px; background: rgb(0 0 0 / 35%); }
.confirm-dialog { width: min(560px, 100%); padding: 22px; border-radius: 10px; background: #fff; }
.confirm-dialog h2 { margin-top: 0; }
.confirm-dialog .el-checkbox { display: block; margin-top: 14px; }
.dialog-actions { justify-content: flex-end; margin-top: 18px; }
.error { color: #b91c1c; }
@media (max-width: 900px) { .filter-grid { grid-template-columns: 1fr; } }
</style>
