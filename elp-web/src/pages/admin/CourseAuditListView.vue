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
  <main class="audit-list-page">
    <header class="page-heading">
      <div class="page-heading-copy">
        <h1>课程审核</h1>
        <p class="muted">通过即发布，驳回必须填写原因。</p>
      </div>
    </header>

    <p class="sr-only" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      class="page-alert"
      type="error"
      :closable="false"
      show-icon
      title="审核列表加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadAudits">重新加载</el-button>
    </el-alert>

    <template v-if="loading || audits">
      <section class="ui-card filter-panel" aria-label="课程审核筛选">
        <el-form class="ui-card-b ui-fbar filter-bar" label-position="left" @submit.prevent="applyFilters">
          <el-form-item label="课程名称" class="ui-fi">
            <el-input v-model="filters.keyword" name="keyword" placeholder="课程名称" clearable />
          </el-form-item>
          <el-form-item label="讲师账号 ID" class="ui-fi">
            <el-input v-model="filters.lecturerId" name="lecturerId" placeholder="可选" clearable />
          </el-form-item>
          <el-form-item label="分类" class="ui-fi">
            <el-select v-model="filters.categoryId" name="categoryId" placeholder="全部分类" clearable>
              <el-option v-for="category in categories" :key="category.id" :label="category.name" :value="category.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="状态" class="ui-fi">
            <el-select v-model="filters.status" name="status">
              <el-option v-for="option in statusOptions" :key="option.value" :label="option.label" :value="option.value" />
            </el-select>
          </el-form-item>
          <el-form-item label="提交开始日期" class="ui-fi">
            <el-input v-model="filters.submittedFrom" name="submittedFrom" type="date" />
          </el-form-item>
          <el-form-item label="提交结束日期" class="ui-fi">
            <el-input v-model="filters.submittedTo" name="submittedTo" type="date" />
          </el-form-item>
          <div class="ui-filter-actions">
            <el-button type="primary" native-type="submit" :loading="loading">筛选</el-button>
            <el-button :disabled="loading" @click="resetFilters">重置</el-button>
          </div>
        </el-form>
      </section>

      <section class="ui-card" aria-label="课程审核列表">
        <el-skeleton v-if="loading && !audits" class="table-skeleton" :rows="8" animated />
        <template v-else-if="audits">
          <div v-if="!loading && audits.items.length === 0" class="ui-empty table-empty">
            <strong class="ui-empty-title">暂无符合条件的课程</strong>
            <p class="ui-empty-desc">请调整筛选条件后再试。</p>
          </div>
          <div v-else class="table-scroll">
            <el-table :data="audits.items" v-loading="loading" stripe>
              <el-table-column label="课程" min-width="240">
                <template #default="{ row }">
                  <div class="ui-cinfo course-cell">
                    <CourseCoverImage :cover="row.cover" :alt="`${row.courseTitle} 封面`" />
                    <div class="course-cell-copy">
                      <strong>{{ row.courseTitle }}</strong>
                      <span class="ui-sub">有效视频 {{ row.validVideoCount }} 个</span>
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
                  <el-tag :type="statusTagTypes[row.status]">{{ statusLabels[row.status] }}</el-tag>
                </template>
              </el-table-column>
              <el-table-column label="审核时间" min-width="170">
                <template #default="{ row }">{{ formatTime(row.reviewedAt) }}</template>
              </el-table-column>
              <el-table-column label="驳回原因" min-width="200" show-overflow-tooltip>
                <template #default="{ row }">{{ row.rejectionReason || '—' }}</template>
              </el-table-column>
              <el-table-column label="操作" width="100" fixed="right">
                <template #default="{ row }">
                  <el-button link type="primary" @click="router.push(`/admin/courses/${row.courseId}/audit`)">
                    审核详情
                  </el-button>
                </template>
              </el-table-column>
            </el-table>
          </div>
        </template>

        <div v-if="audits && audits.total > 0" class="ui-pager table-pagination">
          <span class="ui-total">共 {{ audits.total }} 门课程</span>
          <el-pagination
            :current-page="page"
            :page-size="pageSize"
            :total="audits.total"
            layout="prev, pager, next"
            @current-change="changePage"
          />
        </div>
      </section>
    </template>

    <p class="ui-hint block">查看待审核课程与审核历史；审核操作会再次校验当前版本和发布条件。</p>
  </main>
</template>

<style scoped>
/* 设计稿 18-课程审核列表：页头 + 标签在左的单行筛选条 + 表格卡片（课程缩略图、状态标签、分页）+ 说明 */
.audit-list-page {
  min-width: 0;
}

.page-heading {
  margin-bottom: 16px;
}

.page-alert {
  margin-bottom: 16px;
}

.filter-panel {
  margin-bottom: 14px;
}

.filter-bar {
  margin-bottom: 0;
}

.table-skeleton {
  padding: 24px;
}

.table-scroll {
  width: 100%;
  min-width: 0;
  overflow-x: auto;
}

/* 表格课程单元格：44×28 封面缩略 + 标题行 + 有效视频数 */
.course-cell {
  align-items: center;
}

.course-cell-copy {
  min-width: 0;
}

.course-cell-copy strong {
  display: block;
  color: var(--elp-text);
  font-size: 13px;
  font-weight: 400;
}

.course-cell :deep(.cover-image) {
  width: 44px;
  height: 28px;
  min-height: 28px;
  flex: 0 0 44px;
  border-radius: 4px;
}

@media (max-width: 760px) {
  .page-heading {
    align-items: flex-start;
    flex-direction: column;
  }

  .page-actions {
    width: 100%;
  }

  .filter-bar {
    align-items: flex-start;
    flex-direction: column;
  }

  .filter-bar .ui-fi {
    width: 100%;
    white-space: normal;
  }

  .filter-bar .ui-fi :deep(.el-form-item__content) {
    flex: 1 1 auto;
    min-width: 0;
  }

  .filter-bar .ui-fi :deep(.el-input),
  .filter-bar .ui-fi :deep(.el-select) {
    width: 100%;
  }

  .ui-filter-actions {
    flex-wrap: wrap;
    margin-left: 0;
  }

  .table-pagination {
    flex-wrap: wrap;
  }
}
</style>
