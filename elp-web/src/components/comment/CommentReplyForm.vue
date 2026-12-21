<script setup lang="ts">
import { ref } from 'vue'

const props = withDefaults(
  defineProps<{
    submitting?: boolean
  }>(),
  { submitting: false },
)

const emit = defineEmits<{
  submit: [content: string]
  cancel: []
}>()

const content = ref('')
const error = ref('')

function submit(): void {
  if (props.submitting) return
  const value = content.value.trim()
  if (!value) {
    error.value = '请输入回复内容。'
    return
  }
  if (value.length > 1000) {
    error.value = '回复内容不能超过 1000 字。'
    return
  }
  error.value = ''
  emit('submit', value)
}
</script>

<template>
  <div class="comment-reply-form">
    <label class="sr-only" for="comment-reply-content">回复</label>
    <textarea
      id="comment-reply-content"
      v-model="content"
      class="ui-ta"
      maxlength="1000"
      rows="2"
      placeholder="写下你的回复…"
      :disabled="submitting"
    />
    <div class="actions">
      <button type="button" class="ui-btn primary sm" :disabled="submitting" @click="submit">
        {{ submitting ? '正在发布' : '发布回复' }}
      </button>
      <button type="button" class="ui-btn sm" :disabled="submitting" @click="emit('cancel')">取消</button>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
  </div>
</template>
<style scoped>
/* 设计稿 06：评论下方的内联回复框 */
.comment-reply-form {
  min-width: 0;
}

.error {
  margin: 8px 0 0;
  color: var(--elp-danger);
  font-size: 12px;
}
</style>
