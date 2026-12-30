<script setup lang="ts">
import type { CommentReply } from '@/api/comment-types'
import CommentReplyForm from '@/components/comment/CommentReplyForm.vue'
import { formatDateTime } from '@/utils/format'

defineOptions({ name: 'CommentReplyTree' })

const props = withDefaults(
  defineProps<{
    replies: CommentReply[]
    lecturerId?: string
    canReply?: boolean
    replyingId?: string
    replySubmitting?: boolean
    depth?: number
  }>(),
  {
    lecturerId: '',
    canReply: false,
    replyingId: '',
    replySubmitting: false,
    depth: 0,
  },
)

const emit = defineEmits<{
  'start-reply': [commentId: string]
  'submit-reply': [commentId: string, content: string]
  'cancel-reply': []
}>()

function isLecturer(reply: CommentReply): boolean {
  if (typeof reply.isLecturerReply === 'boolean') return reply.isLecturerReply
  return Boolean(props.lecturerId && reply.user.id === props.lecturerId)
}

const formatTime = formatDateTime
</script>

<template>
  <ul v-if="replies.length" class="reply-tree" :class="{ 'reply-tree--nested': depth > 0 }" aria-label="回复列表">
    <li v-for="reply in replies" :key="reply.id" class="reply-node">
      <div class="reply-box" :class="{ 'reply-box--nested': depth > 0 }">
        <div class="reply-hd">
          <b class="reply-author">{{ reply.user.displayName }}</b>
          <span v-if="isLecturer(reply)" class="lecturer-badge">讲师回复</span>
          <time class="ui-meta" :datetime="reply.createdAt">{{ formatTime(reply.createdAt) }}</time>
          <button
            v-if="canReply && replyingId !== reply.id"
            type="button"
            class="ui-btn link reply-action"
            @click="emit('start-reply', reply.id)"
          >
            回复
          </button>
        </div>
        <p class="reply-content">{{ reply.content }}</p>
        <div v-if="canReply && replyingId === reply.id" class="reply-inline-form">
          <CommentReplyForm
            :submitting="replySubmitting"
            @submit="emit('submit-reply', reply.id, $event)"
            @cancel="emit('cancel-reply')"
          />
        </div>
      </div>
      <CommentReplyTree
        v-if="reply.replies && reply.replies.length"
        :replies="reply.replies"
        :lecturer-id="lecturerId"
        :can-reply="canReply"
        :replying-id="replyingId"
        :reply-submitting="replySubmitting"
        :depth="depth + 1"
        @start-reply="emit('start-reply', $event)"
        @submit-reply="(id, content) => emit('submit-reply', id, content)"
        @cancel-reply="emit('cancel-reply')"
      />
    </li>
  </ul>
</template>

<style scoped>
.reply-tree {
  display: grid;
  gap: 8px;
  margin: 10px 0 0;
  padding: 0;
  list-style: none;
}

.reply-tree--nested {
  margin-left: 20px;
}

.reply-box {
  padding: 10px 12px;
  border: 1px solid #eef0f3;
  border-radius: 8px;
  background: #f8f9fb;
  font-size: 13px;
  line-height: 1.65;
}

.reply-box--nested {
  border-left: 2px solid #cbd5e1;
  background: #fbfcfd;
}

.reply-hd {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
  font-size: 12px;
}

.reply-author {
  color: var(--elp-text);
  font-weight: 600;
}

.lecturer-badge {
  display: inline-flex;
  align-items: center;
  height: 20px;
  padding: 0 6px;
  border-radius: 4px;
  background: #eef4ff;
  color: #2563eb;
  font-size: 11px;
  font-weight: 500;
}

.reply-action {
  margin-left: auto;
  font-size: 12px;
}

.reply-content {
  margin: 0;
  color: #334155;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.reply-inline-form {
  margin-top: 8px;
}
</style>
