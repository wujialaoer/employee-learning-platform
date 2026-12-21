<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import { getAdminComments, moderateComment } from '@/api/admin/comments'
import type { AdminCommentItem, AdminCommentListData } from '@/api/admin/comment-types'
import { createCommentReply } from '@/api/management/comments'
import { createCourseComment, getCourseComments } from '@/api/comments'
import type { CommentItem, CommentListData, CommentReply } from '@/api/comment-types'
import CommentForm from '@/components/course/CommentForm.vue'
import CommentModerationDialog from '@/components/comment/CommentModerationDialog.vue'
import CommentReplyForm from '@/components/comment/CommentReplyForm.vue'

const props = defineProps<{
  courseId: string
  canComment: boolean
  canReplyComments: boolean
  lecturerId: string
  canModerate?: boolean
  /** 当前登录用户显示名：仅用于发表框左侧的头像字 */
  currentDisplayName?: string
}>()

const comments = ref<CommentListData | null>(null)
const commentForm = ref<InstanceType<typeof CommentForm> | null>(null)
const loading = ref(false)
const submitting = ref(false)
const replyingId = ref('')
const replySubmitting = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载评论……')
const page = ref(1)
const pageSize = ref(20)
let generation = 0
let active = true
const currentInitial = computed(() => initialOf(props.currentDisplayName || '学'))

// 评论处置内联在课程评论区：独立评论管理页已按 CR-14 隐藏，具备 review:moderate 的
// 用户在此切换到管理视图（含已隐藏评论）执行隐藏/恢复，后端仍做权限与版本校验。
const manageMode = ref(false)
const adminComments = ref<AdminCommentListData | null>(null)
const moderationDialog = ref<{ comment: AdminCommentItem; action: 'HIDE' | 'RESTORE'; key: string } | null>(null)
const moderationSubmitting = ref(false)
const listTotal = computed(() =>
  manageMode.value ? (adminComments.value?.total ?? 0) : (comments.value?.total ?? 0),
)
const listTotalPages = computed(() =>
  manageMode.value ? (adminComments.value?.totalPages ?? 1) : (comments.value?.totalPages ?? 1),
)

function newKey(): string {
  return typeof globalThis.crypto?.randomUUID === 'function'
    ? globalThis.crypto.randomUUID()
    : `moderation-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

async function loadAdminComments(): Promise<void> {
  const currentGeneration = ++generation
  const courseId = props.courseId
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载管理视图……'
  try {
    const data = await getAdminComments({ courseId, page: page.value, pageSize: pageSize.value })
    if (!active || currentGeneration !== generation || props.courseId !== courseId) return
    adminComments.value = data
    statusText.value = `管理视图共 ${data.total} 条评论（含已隐藏）。`
  } catch (error) {
    if (!active || currentGeneration !== generation || props.courseId !== courseId) return
    errorMessage.value = error instanceof Error ? error.message : '管理视图加载失败'
    statusText.value = '管理视图加载失败，请重试。'
  } finally {
    if (active && currentGeneration === generation) loading.value = false
  }
}

function toggleManageMode(): void {
  manageMode.value = !manageMode.value
  page.value = 1
  if (manageMode.value) void loadAdminComments()
  else void loadComments()
}

function openModeration(comment: AdminCommentItem, action: 'HIDE' | 'RESTORE'): void {
  moderationDialog.value = { comment, action, key: newKey() }
}

async function submitModeration(payload: {
  action: 'HIDE' | 'RESTORE'
  reason: string
  version: number
}): Promise<void> {
  const current = moderationDialog.value
  if (!current || moderationSubmitting.value) return
  moderationSubmitting.value = true
  errorMessage.value = ''
  statusText.value = '正在提交处置……'
  try {
    await moderateComment(current.comment.id, payload, current.key)
    moderationDialog.value = null
    statusText.value = '处置已生效。'
    await loadAdminComments()
  } catch (error) {
    const code = error instanceof Error && 'code' in error ? String(error.code) : ''
    moderationDialog.value = null
    await loadAdminComments()
    if (code === 'VERSION_CONFLICT') {
      statusText.value = '处置版本已变化，已刷新列表，请重新确认。'
    } else if (code === 'INVALID_STATE_TRANSITION') {
      statusText.value = '评论状态已变化，已刷新列表。'
    } else {
      errorMessage.value = error instanceof Error ? error.message : '处置失败'
      statusText.value = '处置失败，请重试。'
    }
  } finally {
    moderationSubmitting.value = false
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

async function loadComments(): Promise<void> {
  const currentGeneration = ++generation
  const courseId = props.courseId
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载评论……'
  try {
    const data = await getCourseComments(courseId, { page: page.value, pageSize: pageSize.value })
    if (!active || currentGeneration !== generation || props.courseId !== courseId) return
    comments.value = data
    statusText.value = `共 ${data.total} 条公开评论。`
  } catch (error) {
    if (!active || currentGeneration !== generation || props.courseId !== courseId) return
    errorMessage.value = error instanceof Error ? error.message : '评论加载失败'
    statusText.value = '评论加载失败，请重试。'
  } finally {
    if (active && currentGeneration === generation) loading.value = false
  }
}

async function submit(content: string): Promise<void> {
  if (submitting.value) return
  const courseId = props.courseId
  submitting.value = true
  errorMessage.value = ''
  statusText.value = '正在发布评论……'
  try {
    await createCourseComment(courseId, { content })
    if (!active || props.courseId !== courseId) return
    commentForm.value?.reset()
    page.value = 1
    statusText.value = '评论发布成功。'
    await loadComments()
  } catch (error) {
    if (!active || props.courseId !== courseId) return
    errorMessage.value = error instanceof Error ? error.message : '评论发布失败'
    statusText.value = '评论发布失败，输入内容已保留，请主动重试。'
  } finally {
    if (active) submitting.value = false
  }
}

function initialOf(displayName: string): string {
  return Array.from(displayName.trim())[0]?.toUpperCase() || '学'
}

function canReplyTo(_comment: CommentItem): boolean {
  return props.canReplyComments
}

function replyLabel(reply: CommentReply): string {
  return reply.user.id === props.lecturerId ? '讲师' : ''
}

function startReply(commentId: string): void {
  replyingId.value = commentId
  errorMessage.value = ''
  statusText.value = '正在撰写回复。'
}

function cancelReply(): void {
  replyingId.value = ''
}

async function submitReply(commentId: string, content: string): Promise<void> {
  if (replySubmitting.value) return
  const courseId = props.courseId
  replySubmitting.value = true
  errorMessage.value = ''
  statusText.value = '正在发布回复……'
  try {
    await createCommentReply(commentId, content)
    if (!active || props.courseId !== courseId) return
    replyingId.value = ''
    statusText.value = '回复发布成功。'
    await loadComments()
  } catch (error) {
    if (!active || props.courseId !== courseId) return
    errorMessage.value = error instanceof Error ? error.message : '回复发布失败'
    statusText.value = '回复发布失败，草稿已保留，请主动重试。'
  } finally {
    if (active) replySubmitting.value = false
  }
}

function changePage(value: number): void {
  page.value = value
  if (manageMode.value) void loadAdminComments()
  else void loadComments()
}

watch(
  () => props.courseId,
  () => {
    comments.value = null
    adminComments.value = null
    manageMode.value = false
    page.value = 1
    errorMessage.value = ''
    void loadComments()
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  active = false
  generation += 1
})
</script>

<template>
  <section class="comments-panel" aria-labelledby="course-comments-title">
    <div class="ui-card-h">
      <div class="ui-card-t">
        <h2 id="course-comments-title">课程评论区</h2>
        <p v-if="manageMode" class="ui-hint">可自由发布多条评论，所有登录用户均可回复。</p>
      </div>
      <div class="ui-ops">
        <span v-if="canModerate && !manageMode" class="ui-meta">「管理视图（含已隐藏）」仅管理员可见</span>
        <span v-if="manageMode && adminComments" class="ui-meta">{{ adminComments.total }} 条（含已隐藏）</span>
        <span v-else-if="comments" class="ui-meta">{{ comments.total }} 条公开评论</span>
        <button
          v-if="canModerate"
          type="button"
          class="ui-btn sm"
          :aria-pressed="manageMode"
          @click="toggleManageMode"
        >
          {{ manageMode ? '返回公开视图' : '管理视图（含已隐藏）' }}
        </button>
      </div>
    </div>

    <p class="sr-only" role="status" aria-live="polite">{{ statusText }}</p>
    <p v-if="errorMessage" class="ui-note err" role="alert">{{ errorMessage }}</p>

    <div v-if="canComment && !manageMode" class="ui-cmt-in">
      <div class="avatar" aria-hidden="true">{{ currentInitial }}</div>
      <div class="bd">
        <CommentForm ref="commentForm" :submitting="submitting" :disabled="loading" @submit="submit" />
      </div>
    </div>

    <div v-if="loading" class="ui-empty">{{ manageMode ? '正在加载管理视图……' : '正在加载评论……' }}</div>
    <template v-else-if="manageMode">
      <div v-if="!adminComments || adminComments.items.length === 0" class="ui-empty">暂无评论。</div>
      <article v-for="item in adminComments?.items ?? []" :key="item.id" class="ui-cmt comment-item">
        <div class="ui-hd">
          <div class="avatar" aria-hidden="true">{{ initialOf(item.user.displayName) }}</div>
          <div class="who">
            <div class="author">{{ item.user.displayName }}</div>
            <time class="ui-meta" :datetime="item.createdAt">{{ formatTime(item.createdAt) }}</time>
          </div>
          <span class="ui-sp"></span>
          <el-tag size="small" :type="item.moderationStatus === 'HIDDEN' ? 'info' : 'success'">
            {{ item.moderationStatus === 'HIDDEN' ? '已隐藏' : '公开' }}
          </el-tag>
          <button
            v-if="item.moderationStatus === 'VISIBLE'"
            type="button"
            class="ui-btn sm danger"
            @click="openModeration(item, 'HIDE')"
          >
            隐藏
          </button>
          <button v-else type="button" class="ui-btn sm" @click="openModeration(item, 'RESTORE')">恢复</button>
        </div>
        <p class="ui-tx">{{ item.content }}</p>
        <p v-if="item.moderationStatus === 'HIDDEN'" class="ui-meta mod-note">
          处置状态：已隐藏 · 处置版本 v{{ item.moderationVersion }}
        </p>
      </article>
    </template>
    <div v-else-if="comments && comments.items.length === 0" class="ui-empty">暂无公开评论。</div>
    <template v-else>
      <article v-for="comment in comments?.items ?? []" :key="comment.id" class="ui-cmt comment-item">
        <div class="ui-hd">
          <div class="avatar" aria-hidden="true">{{ initialOf(comment.user.displayName) }}</div>
          <div class="who">
            <div class="author">{{ comment.user.displayName }}</div>
            <time class="ui-meta" :datetime="comment.createdAt">{{ formatTime(comment.createdAt) }}</time>
          </div>
          <span v-if="comment.moderationStatus === 'HIDDEN'" class="ui-meta own-hidden">仅自己可见</span>
        </div>
        <p class="ui-tx">{{ comment.content }}</p>
        <div v-if="comment.replies.length" class="replies" aria-label="回复列表">
          <p v-for="reply in comment.replies" :key="reply.id" class="reply-item">
            <b>{{ reply.user.displayName }}<template v-if="replyLabel(reply)">（{{ replyLabel(reply) }}）</template>：</b>{{ reply.content }}
            <time class="ui-meta" :datetime="reply.createdAt">{{ formatTime(reply.createdAt) }}</time>
          </p>
        </div>
        <div v-if="canReplyTo(comment)" class="ui-ft">
          <template v-if="replyingId === comment.id">
            <CommentReplyForm
              class="reply-form"
              :submitting="replySubmitting"
              @submit="submitReply(comment.id, $event)"
              @cancel="cancelReply"
            />
          </template>
          <template v-else>
            <button type="button" class="ui-btn link" @click="startReply(comment.id)">回复</button>
            <span class="ui-meta">{{ comment.replies.length }} 条回复</span>
          </template>
        </div>
      </article>
    </template>

    <div v-if="listTotal > 0" class="ui-pager">
      <span v-if="manageMode" class="ui-meta">
        共 {{ listTotal }} 条（含已隐藏）· 每页 {{ pageSize }} 条
      </span>
      <span v-else class="ui-meta">第 {{ page }} / {{ listTotalPages }} 页</span>
      <div class="ui-pg">
        <button type="button" class="ui-btn sm" :disabled="loading || page <= 1" @click="changePage(page - 1)">上一页</button>
        <button type="button" class="ui-btn sm" :disabled="loading || page >= listTotalPages" @click="changePage(page + 1)">下一页</button>
      </div>
    </div>
    <p v-if="manageMode" class="ui-hint block manage-note">
      管理视图下同时展示公开评论与已隐藏评论，不展示回复列表；已隐藏评论不进入公开列表与公开回复展示，不物理删除，处置记录只追加，课程评分不受影响。
    </p>

    <el-dialog
      v-if="moderationDialog"
      :model-value="true"
      :title="moderationDialog.action === 'HIDE' ? '隐藏评论' : '恢复评论'"
      width="min(520px, calc(100vw - 32px))"
      :close-on-click-modal="false"
      :close-on-press-escape="!moderationSubmitting"
      :show-close="!moderationSubmitting"
      @close="moderationDialog = null"
    >
      <CommentModerationDialog
        :action="moderationDialog.action"
        :version="moderationDialog.comment.moderationVersion"
        :submitting="moderationSubmitting"
        @submit="submitModeration"
        @cancel="moderationDialog = null"
      />
    </el-dialog>
  </section>
</template>
<style scoped>
/* 设计稿 06 / 25：评论区卡 = 标题行 + 发表框（头像 + 输入区）+ 评论（头像 / 内容 / 回复框 / 回复与条数） */
.comments-panel {
  min-width: 0;
}

.avatar {
  display: grid;
  flex: none;
  width: 32px;
  height: 32px;
  place-items: center;
  border-radius: 50%;
  background: var(--elp-primary-soft);
  color: var(--elp-primary);
  font-size: 12px;
  font-weight: 600;
  line-height: 1;
}

.ui-cmt-in .bd {
  flex: 1;
  min-width: 0;
}

.ui-hd .who {
  display: grid;
  min-width: 0;
  line-height: 1.4;
}

.author {
  font-size: 13px;
  font-weight: 500;
}

.ui-card-t {
  display: grid;
  min-width: 0;
  gap: 4px;
}

.ui-card-t .ui-hint {
  margin: 0;
}

.own-hidden {
  margin-left: auto;
}

.mod-note {
  margin: 0 0 0 42px;
}

.manage-note {
  padding: 12px 20px;
  border-top: 1px solid var(--elp-hairline-row);
}

.ui-tx {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.replies {
  display: grid;
  gap: 6px;
  margin: 0 0 8px 42px;
  padding: 10px 12px;
  border-radius: var(--elp-radius-md);
  background: #f8f9fb;
  color: var(--elp-text-secondary);
  font-size: 13px;
}

.reply-item {
  margin: 0;
  line-height: 1.7;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.reply-item b {
  color: var(--elp-text);
  font-weight: 500;
}

.reply-item time {
  margin-left: 8px;
}

.ui-ft .ui-btn.link {
  font-size: 12px;
}

.ui-ft .reply-form {
  flex: 1;
  min-width: 0;
}

.ui-pg {
  margin-left: 0;
}

@media (max-width: 640px) {
  .ui-card-h,
  .ui-hd {
    flex-wrap: wrap;
  }

  .replies,
  .ui-cmt .ui-tx,
  .ui-cmt .ui-ft {
    margin-left: 0;
  }
}
</style>
