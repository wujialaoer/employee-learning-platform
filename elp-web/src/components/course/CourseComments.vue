<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'

import { createCommentReply } from '@/api/management/comments'
import { createCourseComment, getCourseComments } from '@/api/comments'
import type { CommentItem, CommentListData, CommentReply } from '@/api/comment-types'
import CommentForm from '@/components/course/CommentForm.vue'
import CommentReplyForm from '@/components/comment/CommentReplyForm.vue'

const props = defineProps<{
  courseId: string
  canComment: boolean
  canReplyComments: boolean
  currentUserId: string
  lecturerId: string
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

function canReplyTo(comment: CommentItem): boolean {
  return props.canReplyComments && (
    comment.user.id === props.lecturerId || comment.user.id === props.currentUserId
  )
}

function replyLabel(reply: CommentReply): string {
  return reply.user.id === props.lecturerId ? '讲师回复' : '作者回复'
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
  void loadComments()
}

watch(
  () => props.courseId,
  () => {
    comments.value = null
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
    <header class="comments-heading">
      <div>
        <h2 id="course-comments-title">课程评论区</h2>
        <p>可自由发布多条评论，讲师和评论作者均可回复。</p>
      </div>
      <span v-if="comments" class="comment-total">{{ comments.total }} 条公开评论</span>
    </header>

    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
    <p v-if="errorMessage" class="error" role="alert">{{ errorMessage }}</p>

    <div v-if="canComment" class="comment-compose">
      <CommentForm ref="commentForm" :submitting="submitting" :disabled="loading" @submit="submit" />
    </div>

    <div v-if="loading" class="state">正在加载评论……</div>
    <div v-else-if="comments && comments.items.length === 0" class="state">暂无公开评论。</div>
    <template v-else>
      <article v-for="comment in comments?.items ?? []" :key="comment.id" class="comment-item">
        <div class="comment-heading">
          <div class="avatar" aria-hidden="true">{{ comment.user.displayName.trim().slice(0, 1) || '学' }}</div>
          <div>
            <strong>{{ comment.user.displayName }}</strong>
            <time :datetime="comment.createdAt">{{ formatTime(comment.createdAt) }}</time>
          </div>
          <span v-if="comment.moderationStatus === 'HIDDEN'" class="hidden-note">仅自己可见</span>
        </div>
        <p class="content">{{ comment.content }}</p>
        <div v-if="comment.replies.length" class="replies" aria-label="回复列表">
          <div v-for="reply in comment.replies" :key="reply.id" class="reply-item">
            <div class="reply-meta">
              <strong>{{ reply.user.displayName }}</strong>
              <span>{{ replyLabel(reply) }}</span>
              <time :datetime="reply.createdAt">{{ formatTime(reply.createdAt) }}</time>
            </div>
            <p>{{ reply.content }}</p>
          </div>
        </div>
        <div v-if="canReplyTo(comment)" class="comment-reply-action">
          <CommentReplyForm
            v-if="replyingId === comment.id"
            :submitting="replySubmitting"
            @submit="submitReply(comment.id, $event)"
            @cancel="cancelReply"
          />
          <button v-else type="button" @click="startReply(comment.id)">回复</button>
        </div>
      </article>
    </template>

    <div v-if="comments && comments.total > 0" class="pagination">
      <button type="button" :disabled="loading || page <= 1" @click="changePage(page - 1)">上一页</button>
      <span aria-current="page">{{ page }} / {{ comments.totalPages }}</span>
      <button type="button" :disabled="loading || page >= comments.totalPages" @click="changePage(page + 1)">下一页</button>
    </div>
  </section>
</template>

<style scoped>
.comments-panel {
  display: grid;
  gap: 16px;
}

.comments-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

h2,
p {
  margin-top: 0;
}

.comment-total,
.status,
.hidden-note {
  color: var(--elp-muted);
  font-size: 13px;
}

.error {
  color: var(--elp-danger);
}

.comment-compose {
  padding: 16px;
  border: 1px solid var(--elp-border);
  border-radius: var(--elp-radius-md, 10px);
  background: var(--elp-surface-soft);
}

.state {
  padding: 24px;
  color: var(--elp-muted);
  text-align: center;
}

.comment-item {
  display: grid;
  gap: 12px;
  padding: 18px 0;
  border-top: 1px solid var(--elp-border);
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

.avatar {
  display: grid;
  width: 34px;
  height: 34px;
  place-items: center;
  border-radius: 50%;
  background: var(--elp-primary-soft);
  color: var(--elp-primary-dark);
  font-weight: 700;
}

.content {
  margin: 0;
  line-height: 1.7;
  white-space: pre-wrap;
}

.replies {
  display: grid;
  gap: 10px;
  margin-left: 44px;
  padding: 12px 14px;
  border-radius: var(--elp-radius-md, 10px);
  background: var(--elp-surface-soft);
}

.reply-item p {
  margin: 6px 0 0;
  line-height: 1.7;
  white-space: pre-wrap;
}

.reply-meta span {
  color: var(--elp-primary);
  font-size: 12px;
}

.comment-reply-action {
  display: flex;
  justify-content: flex-end;
}

.comment-reply-action > button {
  min-height: 34px;
  padding: 6px 12px;
  border: 1px solid var(--elp-border);
  border-radius: 6px;
  background: var(--elp-surface);
  color: var(--elp-primary-dark);
  cursor: pointer;
}

.pagination {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
}

.pagination button {
  min-height: 34px;
  padding: 6px 12px;
  border: 1px solid var(--elp-border);
  border-radius: 6px;
  background: var(--elp-surface);
  color: var(--elp-text);
  cursor: pointer;
}

.pagination button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

@media (max-width: 640px) {
  .comments-heading {
    flex-direction: column;
  }

  .replies {
    margin-left: 0;
  }
}
</style>
