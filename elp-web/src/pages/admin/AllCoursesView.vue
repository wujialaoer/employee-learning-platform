<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { getAdminCategories } from '@/api/admin/categories'
import { changeCourseStatus } from '@/api/admin/course-status'
import { ApiError } from '@/api/client'
import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { listCourses, newIdempotencyKey, deleteCourse } from '@/api/management/courses'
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
const deleteTarget = ref<ManagementCourseItem | null>(null)
const deleteError = ref('')
const deletingId = ref('')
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

function closeOfflineDialog(): void {
  if (submitting.value) return
  offlineTarget.value = null
  offlineError.value = ''
}

function openDelete(course: ManagementCourseItem): void {
  deleteTarget.value = course
  deleteError.value = ''
}

function closeDeleteDialog(): void {
  if (deletingId.value) return
  deleteTarget.value = null
  deleteError.value = ''
}

async function confirmDelete(): Promise<void> {
  const target = deleteTarget.value
  if (!target || deletingId.value) return
  deletingId.value = target.courseId
  deleteError.value = ''
  try {
    await deleteCourse(target.courseId)
    deleteTarget.value = null
    statusText.value = '草稿课程已删除。'
    await loadCourses(true)
  } catch (error) {
    deleteError.value = error instanceof ApiError ? error.message : '删除失败，请稍后重试。'
  } finally {
    deletingId.value = ''
  }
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
  <main class="page-stack all-courses-page">
    <header class="page-heading">
      <div class="page-heading-copy">
        <h1>全部课程</h1>
        <p class="muted">管理员可预览、编辑、审核与下架课程；下架后修改必须重新审核。</p>
      </div>
    </header>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="课程加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadCourses()">重新加载</el-button>
    </el-alert>

    <section v-if="loading || courses" class="table-panel" aria-label="全部课程列表">
      <el-form class="table-toolbar filter-toolbar" label-position="left" @submit.prevent="applyFilters">
        <div class="filter-grid">
          <el-form-item label="课程名称">
            <el-input v-model="filters.keyword" name="keyword" placeholder="课程名称" clearable />
          </el-form-item>
          <el-form-item label="讲师账号 ID">
            <el-input v-model="filters.lecturerId" name="lecturerId" placeholder="可选" clearable />
          </el-form-item>
          <el-form-item label="分类">
            <el-select v-model="filters.categoryId" name="categoryId" class="full-width" clearable placeholder="全部分类">
              <el-option v-for="category in categories" :key="category.id" :label="category.name" :value="category.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="状态">
            <el-select v-model="filters.status" name="status" class="full-width" clearable placeholder="全部状态">
              <el-option v-for="option in statusOptions" :key="option.value" :label="option.label" :value="option.value" />
            </el-select>
          </el-form-item>
          <el-form-item label="提交开始日期">
            <el-input v-model="filters.submittedFrom" name="submittedFrom" type="date" />
          </el-form-item>
          <el-form-item label="提交结束日期">
            <el-input v-model="filters.submittedTo" name="submittedTo" type="date" />
          </el-form-item>
        </div>
        <div class="filter-actions">
          <el-button type="primary" native-type="submit" :loading="loading">筛选</el-button>
          <el-button :disabled="loading" @click="resetFilters">重置</el-button>
        </div>
      </el-form>

      <el-skeleton v-if="loading && !courses" class="table-skeleton" :rows="8" animated />
      <template v-else-if="courses">
        <div v-if="!loading && courses.items.length === 0" class="page-empty table-empty">
          <strong>暂无符合条件的课程</strong>
          <p>请调整筛选条件后再试。</p>
        </div>
        <div v-else class="table-scroll">
          <el-table :data="courses.items" v-loading="loading" stripe>
          <el-table-column label="课程" min-width="240">
            <template #default="{ row }">
              <div class="course-cell">
                <CourseCoverImage :cover="row.cover" :alt="`${row.courseTitle} 封面`" />
                <div class="course-cell-copy">
                  <strong>{{ row.courseTitle }}</strong>
                  <span class="muted">版本 {{ row.version }}</span>
                </div>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="lecturer.displayName" label="讲师" min-width="120" />
          <el-table-column prop="category.name" label="分类" min-width="120" />
          <el-table-column label="状态" width="110">
            <template #default="{ row }">
              <el-tag :type="statusTagTypes[row.status]" size="small">{{ statusLabels[row.status] }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="更新时间" min-width="170">
            <template #default="{ row }">{{ formatTime(row.updatedAt) }}</template>
          </el-table-column>
          <el-table-column label="操作" min-width="300" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="router.push(`/lecturer/courses/${row.courseId}/preview`)">预览</el-button>
              <el-button v-if="row.capabilities.canEdit" link type="primary" @click="router.push(`/lecturer/courses/${row.courseId}/edit`)">编辑</el-button>
              <el-button v-if="row.status !== 'DRAFT'" link type="primary" @click="router.push(`/admin/courses/${row.courseId}/audit`)">审核详情</el-button>
              <el-button v-if="row.status === 'PUBLISHED'" link type="danger" :disabled="submitting" @click="openOffline(row)">下架</el-button>
              <el-button
                v-if="row.status === 'DRAFT'"
                link
                type="danger"
                :disabled="deletingId === row.courseId"
                @click="openDelete(row)"
              >删除</el-button>
            </template>
          </el-table-column>
          </el-table>
        </div>
      </template>

      <div v-if="courses && courses.total > 0" class="table-footer table-pagination">
        <el-pagination
          :current-page="page"
          :page-size="pageSize"
          :total="courses.total"
          layout="prev, pager, next, total"
          @current-change="page = $event; loadCourses()"
        />
      </div>
    </section>

    <el-dialog
      v-if="offlineTarget"
      :model-value="true"
      title="确认下架课程"
      width="min(560px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      :close-on-press-escape="!submitting"
      :show-close="!submitting"
      @close="closeOfflineDialog"
    >
      <el-form label-position="top" @submit.prevent="confirmOffline">
        <p class="dialog-course">
          {{ offlineTarget.courseTitle }}（版本 {{ offlineTarget.version }}）下架后将立即对学员隐藏，历史学习记录保留。
        </p>
        <el-form-item label="下架原因（可选）">
          <el-input
            v-model="offlineReason"
            type="textarea"
            :rows="3"
            maxlength="1000"
            placeholder="下架原因（可选）"
            :disabled="submitting"
          />
        </el-form-item>
        <el-checkbox v-model="offlineConfirmed" :disabled="submitting">我已确认下架影响。</el-checkbox>
        <p v-if="offlineError" class="error" role="alert">{{ offlineError }}</p>
      </el-form>
      <template #footer>
        <el-button :disabled="submitting" @click="closeOfflineDialog">取消</el-button>
        <el-button type="danger" :loading="submitting" :disabled="submitting" @click="confirmOffline">确认下架</el-button>
      </template>
    </el-dialog>

    <el-dialog
      :model-value="deleteTarget !== null"
      title="删除草稿课程"
      width="min(480px, 92vw)"
      :close-on-click-modal="!deletingId"
      @update:model-value="(value) => { if (!value) closeDeleteDialog() }"
    >
      <p>确定删除草稿课程「{{ deleteTarget?.courseTitle }}」吗？</p>
      <p class="muted">仅无章节、视频、审核、学习、评分、评论和媒体任务的空草稿可删除；操作不可撤销。</p>
      <p v-if="deleteError" class="error" role="alert">{{ deleteError }}</p>
      <template #footer>
        <el-button :disabled="Boolean(deletingId)" @click="closeDeleteDialog">取消</el-button>
        <el-button type="danger" :loading="Boolean(deletingId)" @click="confirmDelete">确认删除</el-button>
      </template>
    </el-dialog>
  </main>
</template>

<style scoped>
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

.filter-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.filter-grid {
  display: flex;
  flex: 1 1 auto;
  flex-wrap: wrap;
  gap: 10px;
  min-width: 0;
}

.filter-grid :deep(.el-form-item) {
  min-width: 0;
  margin: 0;
}

.filter-grid :deep(.el-input),
.filter-grid :deep(.el-select) {
  width: 160px;
}

.filter-grid :deep(.el-input__wrapper),
.filter-grid :deep(.el-select__wrapper) {
  min-height: 32px;
}

.filter-actions {
  display: flex;
  flex: 0 0 auto;
  flex-wrap: wrap;
  gap: 10px;
  margin-left: auto;
}

.full-width {
  width: 160px;
}

.table-skeleton {
  padding: 24px;
}

.table-empty {
  border: 0;
  border-radius: 0;
  box-shadow: none;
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

.course-cell {
  display: flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.course-cell-copy {
  min-width: 0;
}

.course-cell :deep(.cover-image) {
  width: 88px;
  height: 50px;
  min-height: 50px;
  flex: 0 0 88px;
}

.course-cell span {
  display: block;
  margin-top: 4px;
}

.course-cell strong {
  overflow: hidden;
  color: var(--elp-text);
  font-size: 14px;
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.dialog-course {
  margin: 0 0 18px;
  color: var(--elp-muted);
  line-height: 1.7;
}

.error {
  margin: 14px 0 0;
  color: var(--elp-danger);
  font-size: 13px;
}

@media (max-width: 760px) {
  .page-heading {
    align-items: flex-start;
    flex-direction: column;
  }

  .page-actions {
    width: 100%;
  }

  .table-pagination {
    justify-content: flex-start;
  }
}

@media (max-width: 520px) {
  .filter-actions :deep(.el-button) {
    flex: 1;
  }
}
</style>
