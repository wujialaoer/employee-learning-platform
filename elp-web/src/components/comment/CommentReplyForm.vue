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
    <label for="comment-reply-content">回复</label>
    <textarea
      id="comment-reply-content"
      v-model="content"
      maxlength="1000"
      rows="3"
      :disabled="submitting"
    />
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <div class="actions">
      <button type="button" class="primary" :disabled="submitting" @click="submit">
        {{ submitting ? '正在发布' : '发布回复' }}
      </button>
      <button type="button" :disabled="submitting" @click="emit('cancel')">取消</button>
    </div>
  </div>
</template>

<style scoped>
.comment-reply-form {
  display: grid;
  min-width: 0;
  gap: 9px;
}

label {
  color: var(--elp-text);
  font-size: 13px;
  font-weight: 650;
}

textarea {
  width: 100%;
  min-width: 0;
  padding: 11px 12px;
  border: 1px solid var(--elp-border);
  border-radius: var(--elp-radius-sm);
  background: var(--elp-surface);
  color: var(--elp-text);
  line-height: 1.65;
  resize: vertical;
}

.error {
  margin: 0;
  color: var(--elp-danger);
  font-size: 13px;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

button {
  min-height: 36px;
  padding: 8px 14px;
  border: 1px solid var(--elp-border);
  border-radius: var(--elp-radius-sm);
  background: var(--elp-surface);
  color: var(--elp-text);
  font-weight: 600;
  cursor: pointer;
}

.primary {
  border-color: var(--elp-primary);
  background: var(--elp-primary);
  color: var(--elp-surface);
}

button:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
</style>
