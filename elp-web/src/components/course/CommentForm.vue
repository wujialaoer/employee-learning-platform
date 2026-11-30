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
    <label for="course-comment-content">发表评论</label>
    <textarea
      id="course-comment-content"
      v-model="content"
      name="content"
      maxlength="500"
      rows="4"
      placeholder="请输入 1～500 字评论"
      :disabled="disabled || submitting"
    />
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <button type="submit" class="primary" :disabled="disabled || submitting">
      {{ submitting ? '正在提交' : '发布评论' }}
    </button>
  </form>
</template>

<style scoped>
.comment-form {
  display: grid;
  gap: 10px;
}

label {
  font-weight: 600;
}

textarea {
  width: 100%;
  padding: 8px 10px;
  border: 1px solid var(--elp-border, #d1d5db);
  border-radius: 6px;
  resize: vertical;
}

.error {
  margin: 0;
  color: var(--elp-danger, #b91c1c);
}

.primary {
  justify-self: start;
  padding: 8px 14px;
  border: 0;
  border-radius: 6px;
  background: var(--elp-primary, #2563eb);
  color: #fff;
  cursor: pointer;
}

.primary:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
</style>
