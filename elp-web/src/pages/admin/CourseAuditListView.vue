<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { getCourseAudits } from '@/api/admin/course-audits'
import type { CourseAuditStatus } from '@/api/admin/course-audits'
import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { getEnabledCategories } from '@/api/management/courses'
import type { CategoryData, CourseListData, CourseStatus } from '@/api/management/types'
import CourseCoverImage from '@/components/course/CourseCoverImage.vue'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()
const audits = ref<CourseListData | null>(null)
const categories = ref<CategoryData[]>([])
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载课程审核列表……')
const filters = reactive({
  keyword: '',
  lecturerId: '',
  categoryId: '',
  status: 'PENDING_REVIEW' as CourseAuditStatus | '',
  submittedFrom: '',
  submittedTo: '',
})
const page = ref(1)
const pageSize = ref(20)
const statusOptions: Array<{ value: CourseAuditStatus; label: string }> = [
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
const statusTagTypes: Record<CourseStatus, 'info' | 'warning' | 'success' | 'danger'> = {
  DRAFT: 'info',
  PENDING_REVIEW: 'warning',
  PUBLISHED: 'success',
  REJECTED: 'danger',
  OFFLINE: 'info',
}

async function loadAudits(): Promise<void> {
  if (loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载课程审核列表……'
  try {
    audits.value = await getCourseAudits({
      keyword: filters.keyword || undefined,
      lecturerId: filters.lecturerId || undefined,
      categoryId: filters.categoryId || undefined,
      status: filters.status || undefined,
      submittedFrom: filters.submittedFrom || undefined,
      submittedTo: filters.submittedTo || undefined,
      page: page.value,
      pageSize: pageSize.value,
    })
    statusText.value = `共 ${audits.value.total} 门课程。`
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation('/admin/course-audits'))
      return
    }
    errorMessage.value = error instanceof Error ? error.message : '审核列表加载失败'
    statusText.value = '审核列表加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

async function loadCategories(): Promise<void> {
  try {
    categories.value = await getEnabledCategories()
  } catch {
    categories.value = []
  }
}

function applyFilters(): void {
  page.value = 1
  void loadAudits()
}

function resetFilters(): void {
  filters.keyword = ''
  filters.lecturerId = ''
  filters.categoryId = ''
  filters.status = 'PENDING_REVIEW'
  filters.submittedFrom = ''
  filters.submittedTo = ''
  page.value = 1
  void loadAudits()
}

function changePage(value: number): void {
  page.value = value
  void loadAudits()
}

function formatTime(value: string | null): string {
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

onMounted(() => {
  void loadCategories()
  void loadAudits()
})
</script>

<template>
  <main class="page-stack">
    <div class="page-heading">
      <div>
        <h1>课程审核</h1>
        <p class="muted">查看待审核课程与审核历史；审核操作会再次校验当前版本和发布条件。</p>
      </div>
      <el-button @click="router.push('/admin/dashboard')">返回工作台</el-button>
    </div>

    <el-card class="filter-card">
      <el-form label-position="top" @submit.prevent="applyFilters">
        <div class="filter-grid">
          <el-form-item label="课程名称">
            <el-input v-model="filters.keyword" name="keyword" placeholder="课程名称" clearable />
          </el-form-item>
          <el-form-item label="讲师账号 ID">
            <el-input v-model="filters.lecturerId" name="lecturerId" placeholder="可选" clearable />
          </el-form-item>
          <el-form-item label="分类">
            <el-select v-model="filters.categoryId" name="categoryId" placeholder="全部分类" clearable class="full-width">
              <el-option v-for="category in categories" :key="category.id" :label="category.name" :value="category.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="状态">
            <el-select v-model="filters.status" name="status" class="full-width">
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
    </el-card>

    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="审核列表加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadAudits">重新加载</el-button>
    </el-alert>
    <div v-if="loading" class="state">正在加载课程审核列表……</div>
    <el-empty v-else-if="audits && audits.items.length === 0" description="暂无符合条件的课程" />
    <el-table v-else-if="audits" :data="audits.items" stripe>
      <el-table-column label="课程" min-width="240">
        <template #default="{ row }">
          <div class="course-cell">
            <CourseCoverImage :cover="row.cover" :alt="`${row.courseTitle} 封面`" />
            <div>
              <strong>{{ row.courseTitle }}</strong>
              <span class="muted">有效视频 {{ row.validVideoCount }} 个</span>
            </div>
          </div>
        </template>
      </el-table-column>
      <el-table-column prop="lecturer.displayName" label="讲师" min-width="120" />
      <el-table-column prop="category.name" label="分类" min-width="120" />
      <el-table-column label="提交时间" min-width="170">
        <template #default="{ row }">{{ formatTime(row.submittedAt) }}</template>
      </el-table-column>
      <el-table-column label="状态" width="110">
        <template #default="{ row }">
          <el-tag :type="statusTagTypes[row.status]" size="small">{{ statusLabels[row.status] }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="审核时间" min-width="170">
        <template #default="{ row }">{{ formatTime(row.reviewedAt) }}</template>
      </el-table-column>
      <el-table-column label="驳回原因" min-width="200" show-overflow-tooltip>
        <template #default="{ row }">{{ row.rejectionReason || '—' }}</template>
      </el-table-column>
      <el-table-column label="操作" width="110" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="router.push(`/admin/courses/${row.courseId}/audit`)">
            审核详情
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-pagination
      v-if="audits && audits.total > 0"
      :current-page="page"
      :page-size="pageSize"
      :total="audits.total"
      layout="prev, pager, next, total"
      @current-change="changePage"
    />
  </main>
</template>

<style scoped>
.page-stack {
  display: grid;
  gap: 18px;
  max-width: 1440px;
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
.status {
  margin: 0;
  color: #6b7280;
  font-size: 13px;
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
  padding: 28px;
  border: 1px dashed #d1d5db;
  border-radius: 8px;
  text-align: center;
}
.course-cell {
  display: flex;
  align-items: center;
  gap: 12px;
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
@media (max-width: 900px) {
  .filter-grid {
    grid-template-columns: 1fr;
  }
}
</style>
