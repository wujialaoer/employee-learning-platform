<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import { getAdminComments, moderateComment } from '@/api/admin/comments'
import type {
  AdminCommentItem,
  AdminCommentListData,
} from '@/api/admin/comment-types'
import { describeManagementError, listCourses } from '@/api/management/courses'
import type { CourseListData } from '@/api/management/types'
import CommentModerationDialog from '@/components/comment/CommentModerationDialog.vue'

const comments = ref<AdminCommentListData | null>(null)
const courseOptions = ref<Array<{ id: string; title: string }>>([])
const optionsLoading = ref(false)
const optionsError = ref('')
const loading = ref(false)
const submitting = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载评论……')
const filters = reactive({
  keyword: '',
  courseId: '',
  moderationStatus: '',
  createdFrom: '',
  createdTo: '',
})
const page = ref(1)
const pageSize = ref(20)
const dialog = ref<{ comment: AdminCommentItem; action: 'HIDE' | 'RESTORE'; key: string } | null>(null)

function newKey(): string {
  return typeof globalThis.crypto?.randomUUID === 'function'
    ? globalThis.crypto.randomUUID()
    : `moderation-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

async function loadComments(): Promise<void> {
  if (loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载评论……'
  try {
    comments.value = await getAdminComments({
      keyword: filters.keyword || undefined,
      courseId: filters.courseId || undefined,
      moderationStatus: (filters.moderationStatus || undefined) as 'VISIBLE' | 'HIDDEN' | undefined,
      createdFrom: filters.createdFrom || undefined,
      createdTo: filters.createdTo || undefined,
      page: page.value,
      pageSize: pageSize.value,
    })
    statusText.value = `共 ${comments.value.total} 条评论。`
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '评论加载失败'
    statusText.value = '评论加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

async function loadAllCourseOptions(): Promise<CourseListData['items']> {
  const items: CourseListData['items'] = []
  let currentPage = 1
  let totalPages = 1
  do {
    const data = await listCourses({ page: currentPage, pageSize: 100 })
    items.push(...data.items)
    totalPages = data.totalPages || Math.ceil(data.total / data.pageSize)
    currentPage += 1
    if (data.items.length === 0) break
  } while (currentPage <= totalPages)
  return items
}

async function loadCourses(): Promise<void> {
  if (optionsLoading.value) return
  optionsLoading.value = true
  optionsError.value = ''
  try {
    const courseItems = await loadAllCourseOptions()
    courseOptions.value = courseItems.map((item) => ({ id: item.courseId, title: item.courseTitle }))
  } catch (error) {
    optionsError.value = describeManagementError(error).message
  } finally {
    optionsLoading.value = false
  }
}

function applyFilters(): void {
  page.value = 1
  void loadComments()
}

function resetFilters(): void {
  Object.assign(filters, {
    keyword: '',
    courseId: '',
    moderationStatus: '',
    createdFrom: '',
    createdTo: '',
  })
  page.value = 1
  void loadComments()
}

function changePage(value: number): void {
  page.value = value
  void loadComments()
}

function openDialog(comment: AdminCommentItem, action: 'HIDE' | 'RESTORE'): void {
  dialog.value = { comment, action, key: newKey() }
}

async function submitModeration(payload: {
  action: 'HIDE' | 'RESTORE'
  reason: string
  version: number
}): Promise<void> {
  const current = dialog.value
  if (!current || submitting.value) return
  submitting.value = true
  errorMessage.value = ''
  statusText.value = '正在提交处置……'
  try {
    await moderateComment(current.comment.id, payload, current.key)
    dialog.value = null
    statusText.value = '处置已生效。'
    await loadComments()
  } catch (error) {
    const code = error instanceof Error && 'code' in error ? String(error.code) : ''
    dialog.value = null
    await loadComments()
    if (code === 'VERSION_CONFLICT') {
      statusText.value = '处置版本已变化，已刷新列表，请重新确认。'
    } else if (code === 'INVALID_STATE_TRANSITION') {
      statusText.value = '评论状态已变化，已刷新列表。'
    } else {
      errorMessage.value = error instanceof Error ? error.message : '处置失败'
      statusText.value = '处置失败，请重试。'
    }
  } finally {
    submitting.value = false
  }
}

function formatTime(value: string): string {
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
  void loadCourses()
  void loadComments()
})
</script>

<template>
  <main class="page-stack admin-comments">
    <header class="page-heading">
      <div class="page-heading-copy">
        <span class="page-eyebrow">平台管理 / 评论治理</span>
        <h1>评论处置</h1>
        <p class="muted">隐藏评论不会出现在公开列表和公开回复展示中；不提供物理删除，不影响课程评分。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadComments">刷新</el-button>
      </div>
    </header>

    <section class="surface-panel comment-filter-panel" aria-labelledby="comment-filter-title">
      <div class="panel-heading">
        <div>
          <h2 id="comment-filter-title">筛选评论</h2>
          <p>按课程、公开状态与创建时间定位需要处置的评论。</p>
        </div>
      </div>
      <el-form label-position="top" @submit.prevent="applyFilters">
        <div class="filter-grid">
          <el-form-item label="关键词">
            <el-input v-model="filters.keyword" name="keyword" placeholder="评论内容或课程标题" clearable />
          </el-form-item>
          <el-form-item label="课程">
            <el-select v-model="filters.courseId" name="courseId" placeholder="全部课程" clearable class="full-width">
              <el-option v-for="course in courseOptions" :key="course.id" :label="course.title" :value="course.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="公开状态">
            <el-select v-model="filters.moderationStatus" name="moderationStatus" placeholder="全部" clearable class="full-width">
              <el-option label="公开" value="VISIBLE" />
              <el-option label="隐藏" value="HIDDEN" />
            </el-select>
          </el-form-item>
          <el-form-item label="开始日期">
            <el-input v-model="filters.createdFrom" name="createdFrom" type="date" />
          </el-form-item>
          <el-form-item label="结束日期">
            <el-input v-model="filters.createdTo" name="createdTo" type="date" />
          </el-form-item>
        </div>
        <div class="filter-actions">
          <el-button type="primary" native-type="submit" :loading="loading">筛选</el-button>
          <el-button :disabled="loading" @click="resetFilters">重置</el-button>
        </div>
      </el-form>
      <el-alert
        v-if="optionsError"
        class="options-error"
        type="error"
        :closable="false"
        show-icon
        title="课程筛选选项加载失败"
        :description="optionsError"
      >
        <el-button type="primary" plain :loading="optionsLoading" @click="loadCourses">重试课程选项</el-button>
      </el-alert>
    </section>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="评论加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadComments">重新加载</el-button>
    </el-alert>

    <section v-if="loading && !comments" class="surface-panel comment-loading" aria-label="正在加载评论">
      <el-skeleton :rows="7" animated />
    </section>
    <div v-else-if="comments && comments.items.length === 0" class="page-empty">
      <strong>暂无符合条件的评论</strong>
      <p>请调整筛选条件后再试。</p>
    </div>

    <div v-else-if="comments" v-loading="loading" class="comment-list" aria-label="评论列表">
      <article v-for="comment in comments.items" :key="comment.id" class="comment-card surface-panel">
        <div class="comment-heading">
          <div class="comment-author">
            <strong>{{ comment.user.displayName }}</strong>
          </div>
          <div class="comment-meta">
            <el-tag :type="comment.moderationStatus === 'HIDDEN' ? 'warning' : 'success'" size="small">
              {{ comment.moderationStatus === 'HIDDEN' ? '已隐藏' : '公开' }}
            </el-tag>
            <time>{{ formatTime(comment.createdAt) }}</time>
          </div>
        </div>
        <p class="course-title">{{ comment.course.title }}</p>
        <p class="content">{{ comment.content }}</p>
        <footer class="comment-footer">
          <span class="muted">处置版本：{{ comment.moderationVersion }}</span>
          <el-button
            v-if="comment.moderationStatus === 'VISIBLE'"
            type="danger"
            size="small"
            :disabled="submitting"
            @click="openDialog(comment, 'HIDE')"
          >
            隐藏评论
          </el-button>
          <el-button
            v-else
            type="primary"
            size="small"
            :disabled="submitting"
            @click="openDialog(comment, 'RESTORE')"
          >
            恢复评论
          </el-button>
        </footer>
      </article>
    </div>

    <div v-if="comments && comments.total > 0" class="table-footer table-pagination">
      <el-pagination
        :current-page="page"
        :page-size="pageSize"
        :total="comments.total"
        layout="prev, pager, next, total"
        @current-change="changePage"
      />
    </div>

    <el-dialog
      v-if="dialog"
      :model-value="true"
      :title="dialog.action === 'HIDE' ? '隐藏评论' : '恢复评论'"
      width="min(520px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      :close-on-press-escape="!submitting"
      :show-close="!submitting"
      @close="dialog = null"
    >
      <CommentModerationDialog
        :action="dialog.action"
        :version="dialog.comment.moderationVersion"
        :submitting="submitting"
        @submit="submitModeration"
        @cancel="dialog = null"
      />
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

.options-error {
  margin-top: 16px;
}

.comment-filter-panel {
  min-width: 0;
  padding: 22px;
}

.filter-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0 16px;
}

.filter-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.page-status {
  min-height: 20px;
  color: var(--elp-muted);
  font-size: 13px;
}

.comment-list {
  display: grid;
  gap: 14px;
}

.comment-card {
  display: grid;
  gap: 12px;
  padding: 20px;
}

.comment-heading,
.comment-meta,
.comment-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.comment-meta {
  color: var(--elp-muted);
  font-size: 12px;
}

.course-title {
  margin: 0;
  color: var(--elp-muted);
  font-size: 13px;
}

.content {
  margin: 0;
  line-height: 1.7;
  white-space: pre-wrap;
}

@media (max-width: 900px) {
  .filter-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .filter-grid,
  .comment-heading,
  .comment-footer {
    grid-template-columns: 1fr;
    flex-direction: column;
    align-items: stretch;
  }
}
</style>
