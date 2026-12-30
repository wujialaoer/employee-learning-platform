<script setup lang="ts">
import { onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'

import { getAdminComments, moderateComment } from '@/api/admin/comments'
import type { AdminCommentItem, AdminCommentListData } from '@/api/admin/comment-types'
import { describeManagementError, listCourses, newIdempotencyKey } from '@/api/management/courses'
import CommentModerationDialog from '@/components/comment/CommentModerationDialog.vue'
import CommentReplyTree from '@/components/comment/CommentReplyTree.vue'
import { useSessionGuard } from '@/composables/useSessionGuard'
import { formatDateTime } from '@/utils/format'

const router = useRouter()
const { handleSessionLost } = useSessionGuard()
const data = ref<AdminCommentListData | null>(null)
const courseOptions = ref<Array<{ id: string; title: string }>>([])
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载评价管理列表……')
const filters = reactive({
  keyword: '',
  courseId: '',
  moderationStatus: '' as '' | 'VISIBLE' | 'HIDDEN',
})
const page = ref(1)
const pageSize = ref(20)
const dialogState = ref<{
  comment: AdminCommentItem
  action: 'HIDE' | 'RESTORE'
  key: string
} | null>(null)
const submitting = ref(false)
let generation = 0

const formatTime = formatDateTime

async function loadCourseOptions(): Promise<void> {
  try {
    const result = await listCourses({ page: 1, pageSize: 100 })
    courseOptions.value = result.items.map((item) => ({
      id: item.courseId,
      title: item.courseTitle,
    }))
  } catch {
    // 筛选选项加载失败不阻塞主列表
  }
}

async function loadComments(): Promise<void> {
  const currentGen = ++generation
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载评价管理列表……'
  try {
    const result = await getAdminComments({
      keyword: filters.keyword.trim() || undefined,
      courseId: filters.courseId || undefined,
      moderationStatus: filters.moderationStatus || undefined,
      page: page.value,
      pageSize: pageSize.value,
    })
    if (currentGen !== generation) return
    data.value = result
    statusText.value = `共 ${result.total} 条评价（含已隐藏）。`
  } catch (error) {
    if (currentGen !== generation) return
    if (await handleSessionLost(error, '/admin/comments')) return
    const display = describeManagementError(error)
    if (display.code === 'FORBIDDEN') {
      await router.replace('/403')
      return
    }
    errorMessage.value = display.message
    statusText.value = '评价管理列表加载失败，请重试。'
  } finally {
    if (currentGen === generation) loading.value = false
  }
}

function applyFilters(): void {
  page.value = 1
  void loadComments()
}

function resetFilters(): void {
  filters.keyword = ''
  filters.courseId = ''
  filters.moderationStatus = ''
  applyFilters()
}

function changePage(next: number): void {
  page.value = next
  void loadComments()
}

function openModeration(comment: AdminCommentItem, action: 'HIDE' | 'RESTORE'): void {
  dialogState.value = { comment, action, key: newIdempotencyKey() }
}

async function submitModeration(payload: {
  action: 'HIDE' | 'RESTORE'
  reason: string
  version: number
}): Promise<void> {
  const current = dialogState.value
  if (!current || submitting.value) return
  submitting.value = true
  errorMessage.value = ''
  statusText.value = '正在提交处置……'
  try {
    await moderateComment(current.comment.id, payload, current.key)
    dialogState.value = null
    statusText.value = payload.action === 'HIDE' ? '评价已隐藏。' : '评价已恢复公开。'
    await loadComments()
  } catch (error) {
    const display = describeManagementError(error)
    dialogState.value = null
    if (display.code === 'VERSION_CONFLICT') {
      statusText.value = '处置版本已变化，已刷新列表，请重新确认。'
    } else if (display.code === 'INVALID_STATE_TRANSITION') {
      statusText.value = '评价状态已变化，已刷新列表。'
    } else {
      errorMessage.value = display.message
      statusText.value = '处置失败，请重试。'
    }
    await loadComments()
  } finally {
    submitting.value = false
  }
}

onBeforeUnmount(() => {
  generation += 1
})

onMounted(() => {
  void loadCourseOptions()
  void loadComments()
})
</script>

<template>
  <main class="page-stack admin-comments">
    <header class="page-heading">
      <div class="page-heading-copy">
        <h1>评价内容管理</h1>
        <p class="muted">
          隐藏评价后，该评价及其下多层回复仅管理端可见，且该用户在本课程的评分不计入平均评分；恢复后重新公开并重新计入平均评分。
        </p>
      </div>
      <div class="page-actions">
        <el-button :loading="loading" @click="loadComments">刷新</el-button>
      </div>
    </header>

    <p class="sr-only" role="status" aria-live="polite">{{ statusText }}</p>

    <section class="ui-card" aria-label="评价筛选">
      <el-form class="ui-card-b ui-fbar" @submit.prevent="applyFilters">
        <el-input
          v-model="filters.keyword"
          placeholder="搜索评价内容或课程"
          clearable
          style="width: 220px"
        />
        <div class="ui-fi">
          课程
          <el-select v-model="filters.courseId" clearable placeholder="全部课程" style="width: 220px" @change="applyFilters">
            <el-option v-for="course in courseOptions" :key="course.id" :label="course.title" :value="course.id" />
          </el-select>
        </div>
        <div class="ui-fi">
          状态
          <el-select v-model="filters.moderationStatus" clearable placeholder="全部状态" style="width: 140px" @change="applyFilters">
            <el-option label="公开" value="VISIBLE" />
            <el-option label="已隐藏" value="HIDDEN" />
          </el-select>
        </div>
        <span class="ui-sp"></span>
        <el-button :disabled="loading" @click="resetFilters">重置</el-button>
        <el-button type="primary" native-type="submit" :loading="loading">筛选</el-button>
      </el-form>
    </section>

    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="操作失败"
      :description="errorMessage"
    />

    <section class="ui-card" aria-label="全平台评价列表">
      <div class="ui-card-h">
        <h2>评价列表</h2>
        <span class="ui-meta">共 {{ data?.total ?? 0 }} 条（含已隐藏）</span>
      </div>

      <div v-if="loading && !data" class="ui-card-b">
        <el-skeleton :rows="6" animated />
      </div>
      <div v-else-if="!data || data.items.length === 0" class="ui-empty">
        暂无符合条件的评价记录。
      </div>
      <div v-else class="comment-list">
        <article v-for="item in data.items" :key="item.id" class="ui-cmt">
          <div class="ui-hd">
            <div class="who">
              <strong>{{ item.user.displayName }}</strong>
              <span class="ui-meta">课程：{{ item.course.title }}</span>
              <span v-if="item.rating !== null && item.rating !== undefined" class="ui-meta">评分：{{ item.rating }} 分</span>
              <span class="ui-meta">处置版本 v{{ item.moderationVersion }}</span>
              <time class="ui-meta" :datetime="item.createdAt">{{ formatTime(item.createdAt) }}</time>
            </div>
            <span class="ui-sp"></span>
            <el-tag size="small" :type="item.moderationStatus === 'HIDDEN' ? 'danger' : 'success'">
              {{ item.moderationStatus === 'HIDDEN' ? '已隐藏' : '公开' }}
            </el-tag>
            <el-button
              v-if="item.moderationStatus === 'VISIBLE'"
              size="small"
              type="danger"
              plain
              @click="openModeration(item, 'HIDE')"
            >
              隐藏
            </el-button>
            <el-button
              v-else
              size="small"
              type="primary"
              plain
              @click="openModeration(item, 'RESTORE')"
            >
              恢复
            </el-button>
          </div>

          <p class="ui-tx">{{ item.content }}</p>

          <div v-if="item.replies && item.replies.length" class="reply-wrap">
            <CommentReplyTree :replies="item.replies" :can-reply="false" />
          </div>
        </article>
      </div>

      <div v-if="data && data.total > 0" class="ui-pager">
        <span class="ui-meta">第 {{ page }} / {{ Math.max(data.totalPages, 1) }} 页</span>
        <div class="ui-pg">
          <button type="button" class="ui-btn sm" :disabled="loading || page <= 1" @click="changePage(page - 1)">上一页</button>
          <button type="button" class="ui-btn sm" :disabled="loading || page >= data.totalPages" @click="changePage(page + 1)">下一页</button>
        </div>
      </div>
    </section>

    <el-dialog
      v-if="dialogState"
      :model-value="true"
      :title="dialogState.action === 'HIDE' ? '隐藏评价' : '恢复评价'"
      width="min(520px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      :close-on-press-escape="!submitting"
      :show-close="!submitting"
      @close="dialogState = null"
    >
      <CommentModerationDialog
        :action="dialogState.action"
        :version="dialogState.comment.moderationVersion"
        :submitting="submitting"
        @submit="submitModeration"
        @cancel="dialogState = null"
      />
    </el-dialog>
  </main>
</template>

<style scoped>
.admin-comments {
  min-width: 0;
}

.who {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.ui-tx {
  margin: 8px 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.reply-wrap {
  margin: 8px 0;
}
</style>
