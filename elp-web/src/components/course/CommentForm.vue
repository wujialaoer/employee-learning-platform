<script setup lang="ts">
import { ref } from 'vue'

const props = withDefaults(
  defineProps<{
    submitting?: boolean
    disabled?: boolean
  }>(),
  { submitting: false, disabled: false },
)

const emit = defineEmits<{
  submit: [content: string]
}>()

const content = ref('')
const error = ref('')

defineExpose({
  reset(): void {
    content.value = ''
    error.value = ''
  },
})

function submit(): void {
  if (props.submitting || props.disabled) return
  const value = content.value.trim()
  if (!value) {
    error.value = '请输入评论内容。'
    return
  }
  if (value.length > 500) {
    error.value = '评论内容不能超过 500 字。'
    return
  }
  error.value = ''
  emit('submit', value)
}
</script>

<template>
  <form class="comment-form" @submit.prevent="submit">
    <label class="sr-only" for="course-comment-content">发表评论</label>
    <textarea
      id="course-comment-content"
      v-model="content"
      class="ui-ta"
      name="content"
      maxlength="500"
      rows="2"
      placeholder="发表你的评论…（纯文本展示）"
      :disabled="disabled || submitting"
    />
    <div class="ops">
      <p class="ui-hint">评论与回复均按纯文本展示，不解析富文本</p>
      <button type="submit" class="ui-btn primary sm" :disabled="disabled || submitting">
        {{ submitting ? '正在提交' : '发布评论' }}
      </button>
    </div>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
  </form>
</template>
<style scoped>
/* 设计稿 06：评论区顶部的发表框（头像由外层提供） */
.comment-form {
  min-width: 0;
}

.error {
  margin: 8px 0 0;
  color: var(--elp-danger);
  font-size: 12px;
}
</style>
