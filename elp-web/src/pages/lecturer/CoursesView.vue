<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import {
  deleteCourse,
  describeManagementError,
  getEnabledCategories,
  listCourses,
} from '@/api/management/courses'
import type {
  CategoryData,
  CourseListData,
  CourseStatus,
  ManagementCourseItem,
} from '@/api/management/types'
import CourseCoverImage from '@/components/course/CourseCoverImage.vue'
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
const deleteTarget = ref<ManagementCourseItem | null>(null)
const deleteError = ref('')
const deletingId = ref('')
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
let requestGeneration = 0

const statusOptions: Array<{ value: CourseStatus; label: string }> = [
  { value: 'DRAFT', label: '草稿' },
  { value: 'PENDING_REVIEW', label: '待审核' },
  { value: 'PUBLISHED', label: '已发布' },
  { value: 'REJECTED', label: '已驳回' },
  { value: 'OFFLINE', label: '已下架' },
]
const statusLabels: Record<CourseStatus, string> = {
  DRAFT: '草稿',
  PENDING_REVIEW: '待审核',
  PUBLISHED: '已发布',
  REJECTED: '已驳回',
  OFFLINE: '已下架',
}
const statusTypes: Record<CourseStatus, 'info' | 'warning' | 'success' | 'danger'> = {
  DRAFT: 'info',
  PENDING_REVIEW: 'warning',
  PUBLISHED: 'success',
  REJECTED: 'danger',
  OFFLINE: 'info',
}

function openDelete(course: ManagementCourseItem): void {
  deleteTarget.value = course
  deleteError.value = ''
}

function closeDelete(): void {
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
    await loadCourses()
  } catch (error) {
    deleteError.value = describeManagementError(error).message
  } finally {
    deletingId.value = ''
  }
}

function formatDateTime(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date)
}

async function loadCourses(): Promise<void> {
  const generation = ++requestGeneration
  const query = {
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
  }
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载课程列表……'
  try {
    const result = await listCourses(query)
    if (generation !== requestGeneration) return
    courses.value = result
    statusText.value = `共 ${result.total} 门课程。`
  } catch (error) {
    if (generation !== requestGeneration) return
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/lecturer/courses'))
      return
    }
    errorMessage.value = describeManagementError(error).message
    statusText.value = '课程列表加载失败，请重试。'
  } finally {
    if (generation === requestGeneration) loading.value = false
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
    <header class="page-heading">
      <div class="page-heading-copy">
        <span class="page-eyebrow">课程管理</span>
        <h1>我的课程</h1>
        <p class="muted">讲师仅显示本人课程；管理员可按讲师筛选全部课程。</p>
      </div>
      <div class="page-actions">
        <PermissionGate :permission="PERMISSIONS.courseCreate">
          <el-button type="primary" @click="goCreate">创建课程</el-button>
        </PermissionGate>
      </div>
    </header>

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

    <section class="table-panel courses-panel" aria-labelledby="course-filter-title">
      <el-form class="table-toolbar filter-toolbar" label-position="top" @submit.prevent="applyFilters">
        <div class="toolbar-heading">
          <h2 id="course-filter-title">课程筛选</h2>
          <p>按课程属性与提交时间缩小结果范围。</p>
        </div>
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
          <el-button :disabled="loading" @click="resetFilters">重置</el-button>
        </div>
      </el-form>

      <div v-loading="loading" class="course-list-body" :aria-busy="loading">
        <el-skeleton v-if="loading && !courses" :rows="6" animated aria-label="正在加载课程列表" />
        <div v-else-if="courses && courses.items.length === 0" class="page-empty table-empty">
          <strong>暂无符合条件的课程</strong>
          <p>可以调整筛选条件，或创建新的课程。</p>
          <PermissionGate v-if="userStore.hasPermission(PERMISSIONS.courseCreate)" :permission="PERMISSIONS.courseCreate">
            <el-button type="primary" plain @click="goCreate">创建课程</el-button>
          </PermissionGate>
        </div>
        <el-table v-else-if="courses" :data="courses.items" stripe>
          <el-table-column label="课程" min-width="320">
            <template #default="{ row }">
              <div class="course-cell">
                <CourseCoverImage :cover="row.cover" :alt="`${row.courseTitle} 封面`" />
                <div class="course-cell-copy">
                  <div class="course-title-row">
                    <strong>{{ row.courseTitle }}</strong>
                    <el-tag :type="row.sensitivity === 'SENSITIVE' ? 'warning' : 'info'" size="small">
                      {{ row.sensitivity === 'SENSITIVE' ? '敏感' : '普通' }}
                    </el-tag>
                  </div>
                  <span class="course-cell-meta">
                    有效视频 {{ row.validVideoCount }} · 已完成视频记录 {{ row.completedVideoRecordCount }} · 学习人数 {{ row.learnerCount }}
                  </span>
                  <p v-if="row.rejectionReason" class="course-rejection">驳回原因：{{ row.rejectionReason }}</p>
                </div>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="category.name" label="分类" min-width="120" />
          <el-table-column prop="lecturer.displayName" label="讲师" min-width="120" />
          <el-table-column label="状态" width="110">
            <template #default="{ row }">
              <el-tag :type="statusTypes[row.status]" size="small">{{ statusLabels[row.status] }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="更新时间" min-width="170">
            <template #default="{ row }">{{ formatDateTime(row.updatedAt) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="220" fixed="right">
            <template #default="{ row }">
              <el-button v-if="row.capabilities.canEdit" link type="primary" @click="goEdit(row.courseId)">编辑</el-button>
              <el-button v-if="row.capabilities.canPreview" link type="primary" @click="goPreview(row.courseId)">预览</el-button>
              <el-button
                v-if="row.status === 'DRAFT'"
                link
                type="danger"
                :disabled="deletingId === row.courseId"
                @click="openDelete(row)"
              >删除</el-button>
              <el-tag v-if="!row.capabilities.canEdit" type="info" size="small">只读</el-tag>
            </template>
          </el-table-column>
        </el-table>
      </div>

      <div v-if="courses && courses.total > 0" class="table-pagination">
        <el-pagination
          :current-page="page"
          :page-size="pageSize"
          :total="courses.total"
          layout="prev, pager, next, total"
          @current-change="changePage"
        />
      </div>
    </section>

    <el-dialog
      :model-value="deleteTarget !== null"
      title="删除草稿课程"
      width="min(480px, 92vw)"
      :close-on-click-modal="!deletingId"
      @update:model-value="(value) => { if (!value) closeDelete() }"
    >
      <p>确定删除草稿课程「{{ deleteTarget?.courseTitle }}」吗？</p>
      <p class="muted">仅无章节、视频、审核、学习、评分、评论和媒体任务的空草稿可删除；操作不可撤销。</p>
      <p v-if="deleteError" class="error" role="alert">{{ deleteError }}</p>
      <template #footer>
        <el-button :disabled="Boolean(deletingId)" @click="closeDelete">取消</el-button>
        <el-button type="danger" :loading="Boolean(deletingId)" @click="confirmDelete">确认删除</el-button>
      </template>
    </el-dialog>
  </main>
</template>

<style scoped>
.courses-page {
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

.courses-panel {
  min-width: 0;
}

.filter-toolbar {
  align-items: flex-end;
}

.toolbar-heading {
  flex: 0 0 180px;
  min-width: 0;
}

.toolbar-heading h2 {
  margin: 0;
  color: var(--elp-navy);
  font-size: 16px;
}

.toolbar-heading p {
  margin: 5px 0 0;
  color: var(--elp-muted);
  font-size: 11px;
  line-height: 1.6;
}

.filter-grid {
  display: grid;
  flex: 1 1 640px;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0 16px;
  min-width: 0;
}

.filter-form :deep(.el-form-item),
.filter-toolbar :deep(.el-form-item) {
  min-width: 0;
  margin-bottom: 0;
}

.filter-toolbar :deep(.el-input),
.filter-toolbar :deep(.el-select) {
  width: 100%;
}

.full-width {
  width: 100%;
}

.filter-actions {
  display: flex;
  flex: 0 0 auto;
  flex-wrap: wrap;
  gap: 8px;
}

.course-list-body {
  min-width: 0;
  padding: 20px;
}

.course-list-body :deep(.el-table) {
  --el-table-header-bg-color: var(--elp-surface-soft);
}

.course-cell {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 12px;
}

.course-cell :deep(.cover-image) {
  width: 88px;
  height: 50px;
  min-height: 50px;
  flex: 0 0 88px;
}

.course-cell-copy {
  display: grid;
  min-width: 0;
  gap: 4px;
}

.course-title-row {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 8px;
}

.course-title-row strong {
  overflow: hidden;
  color: var(--elp-navy);
  font-size: 14px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.course-cell-meta {
  overflow: hidden;
  color: var(--elp-muted);
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.course-rejection {
  margin: 2px 0 0;
  overflow: hidden;
  color: var(--elp-danger);
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.table-empty {
  border: 0;
  border-radius: 0;
  box-shadow: none;
}

.table-pagination {
  overflow-x: auto;
}

@media (max-width: 1180px) {
  .toolbar-heading,
  .filter-grid {
    flex-basis: 100%;
  }
}

@media (max-width: 820px) {
  .filter-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .course-list-body {
    padding: 16px;
  }
}

@media (max-width: 640px) {
  .page-heading {
    align-items: flex-start;
    flex-direction: column;
  }

  .page-actions {
    width: 100%;
  }

  .filter-toolbar {
    align-items: stretch;
    flex-direction: column;
  }

  .filter-grid {
    grid-template-columns: 1fr;
  }

  .table-pagination {
    justify-content: flex-start;
  }
}

@media (max-width: 460px) {
  .filter-actions :deep(.el-button) {
    flex: 1;
  }
}

@media (prefers-reduced-motion: reduce) {
  .course-list-body :deep(.el-table__row) {
    transition: none;
  }
}
</style>
