<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'

import { createCommentReply, getManagementComments } from '@/api/management/comments'
import type {
  ManagementCommentItem,
  ManagementCommentListData,
} from '@/api/management/comment-types'
import { listCourses } from '@/api/management/courses'
import CommentReplyForm from '@/components/comment/CommentReplyForm.vue'

const comments = ref<ManagementCommentListData | null>(null)
const courseOptions = ref<Array<{ id: string; title: string }>>([])
const loading = ref(false)
const submitting = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载评论……')
const replyingId = ref('')
const filters = reactive({
  courseId: '',
  replied: '',
  createdFrom: '',
  createdTo: '',
})
const page = ref(1)
const pageSize = ref(20)

async function loadComments(): Promise<void> {
  if (loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载评论……'
  try {
    comments.value = await getManagementComments({
      courseId: filters.courseId || undefined,
      replied: filters.replied === '' ? undefined : filters.replied === 'true',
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

async function loadCourses(): Promise<void> {
  try {
    const data = await listCourses({ pageSize: 100 })
    courseOptions.value = data.items.map((item) => ({ id: item.courseId, title: item.courseTitle }))
  } catch {
    courseOptions.value = []
  }
}

function applyFilters(): void {
  page.value = 1
  void loadComments()
}

function resetFilters(): void {
  Object.assign(filters, { courseId: '', replied: '', createdFrom: '', createdTo: '' })
  page.value = 1
  void loadComments()
}

function changePage(value: number): void {
  page.value = value
  void loadComments()
}

function startReply(comment: ManagementCommentItem): void {
  replyingId.value = comment.id
  statusText.value = '正在撰写回复。'
}

async function submitReply(comment: ManagementCommentItem, content: string): Promise<void> {
  if (submitting.value) return
  submitting.value = true
  errorMessage.value = ''
  statusText.value = '正在发布回复……'
  try {
    await createCommentReply(comment.id, content)
    replyingId.value = ''
    statusText.value = '回复已发布。'
    await loadComments()
  } catch (error) {
    errorMessage.value = error instanceof Error ? error.message : '回复发布失败'
    statusText.value = '回复发布失败，草稿已保留，请主动重试。'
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
  <main class="page-stack comments-page">
    <header class="page-heading">
      <div class="page-heading-copy">
        <span class="page-eyebrow">评论管理</span>
        <h1>课程评论</h1>
        <p class="muted">仅显示本人课程评论；隐藏评论仍可回复，但不会在学员端公开。</p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadComments">刷新评论</el-button>
      </div>
    </header>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>

    <section class="table-panel comment-filter-panel" aria-labelledby="comment-filter-title">
      <el-form class="table-toolbar filter-toolbar" label-position="top" @submit.prevent="applyFilters">
        <div class="toolbar-heading">
          <h2 id="comment-filter-title">评论筛选</h2>
          <p>按课程、回复状态与日期查找评论。</p>
        </div>
        <div class="filter-grid">
          <el-form-item label="课程">
            <el-select v-model="filters.courseId" name="courseId" placeholder="全部课程" clearable class="full-width">
              <el-option v-for="course in courseOptions" :key="course.id" :label="course.title" :value="course.id" />
            </el-select>
          </el-form-item>
          <el-form-item label="回复状态">
            <el-select v-model="filters.replied" name="replied" placeholder="全部" clearable class="full-width">
              <el-option label="已回复" value="true" />
              <el-option label="未回复" value="false" />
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
    </section>

    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="评论操作失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadComments">重新加载</el-button>
    </el-alert>

    <section class="table-panel comment-list-panel" aria-label="课程评论列表" :aria-busy="loading">
      <div class="table-toolbar comment-list-toolbar">
        <div class="panel-heading">
          <div>
            <h2>评论列表</h2>
            <p>查看学员评论并发布多条讲师回复。</p>
          </div>
        </div>
        <span class="result-count">{{ comments?.total ?? 0 }} 条评论</span>
      </div>

      <el-skeleton v-if="loading && !comments" :rows="6" animated aria-label="正在加载评论" />

      <div v-else-if="comments && comments.items.length === 0" class="page-empty table-empty">
        <strong>暂无符合条件的评论</strong>
        <p>可以调整筛选条件，查看其他课程的评论。</p>
      </div>

      <div v-else-if="comments" class="comment-list">
        <article v-for="comment in comments.items" :key="comment.id" class="comment-card">
          <div class="comment-heading">
            <span class="comment-avatar" aria-hidden="true">{{ comment.user.displayName.trim().slice(0, 1) || '学' }}</span>
            <strong>{{ comment.user.displayName }}</strong>
            <el-tag v-if="comment.moderationStatus === 'HIDDEN'" type="warning" size="small">已隐藏</el-tag>
            <time :datetime="comment.createdAt">{{ formatTime(comment.createdAt) }}</time>
          </div>

          <p class="course-title"><span>课程</span><strong>{{ comment.course.title }}</strong></p>
          <p class="content">{{ comment.content }}</p>

          <div v-if="comment.replies.length" class="reply-list" aria-label="讲师回复列表">
            <div v-for="reply in comment.replies" :key="reply.id" class="reply-item">
              <div class="reply-meta">
                <strong>{{ reply.user.displayName }}</strong>
                <span>讲师回复</span>
                <time :datetime="reply.createdAt">{{ formatTime(reply.createdAt) }}</time>
              </div>
              <p>{{ reply.content }}</p>
            </div>
          </div>

          <div class="comment-actions">
            <CommentReplyForm
              v-if="replyingId === comment.id"
              :submitting="submitting"
              @submit="submitReply(comment, $event)"
              @cancel="replyingId = ''"
            />
            <el-button v-else type="primary" size="small" @click="startReply(comment)">
              添加回复
            </el-button>
          </div>
        </article>
      </div>

      <div v-if="comments && comments.total > 0" class="table-pagination">
        <el-pagination
          :current-page="page"
          :page-size="pageSize"
          :total="comments.total"
          layout="prev, pager, next, total"
          @current-change="changePage"
        />
      </div>
    </section>
  </main>
</template>

<style scoped>
.comments-page {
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

.comment-filter-panel,
.comment-list-panel {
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
  flex: 1 1 620px;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0 16px;
  min-width: 0;
}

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

.comment-list-toolbar .panel-heading {
  margin-bottom: 0;
}

.result-count {
  color: var(--elp-muted);
  font-size: 12px;
  white-space: nowrap;
}

.comment-list {
  display: grid;
  gap: 14px;
}

.comment-card {
  display: grid;
  gap: 12px;
  padding: 18px;
  border: 1px solid var(--elp-border);
  border-radius: var(--elp-radius-md, 10px);
  background: var(--elp-surface);
}

.comment-heading,
.reply-meta {
  display: flex;
  align-items: center;
  gap: 10px;
}

.comment-heading time,
.reply-meta time {
  margin-left: auto;
  color: var(--elp-muted);
  font-size: 12px;
}

.comment-avatar {
  display: grid;
  width: 34px;
  height: 34px;
  place-items: center;
  border-radius: 50%;
  background: var(--elp-primary-soft);
  color: var(--elp-primary-dark);
  font-weight: 700;
}

.course-title {
  margin: 0;
  color: var(--elp-muted);
  font-size: 13px;
}

.course-title span {
  margin-right: 8px;
}

.content,
.reply-item p {
  margin: 0;
  line-height: 1.7;
  white-space: pre-wrap;
}

.reply-list {
  display: grid;
  gap: 10px;
  padding: 12px 14px;
  border-radius: var(--elp-radius-md, 10px);
  background: var(--elp-surface-soft);
}

.reply-meta span {
  color: var(--elp-primary);
  font-size: 12px;
}

.comment-actions {
  display: flex;
  justify-content: flex-end;
}

@media (max-width: 900px) {
  .filter-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .filter-grid {
    grid-template-columns: 1fr;
  }
}
</style>
