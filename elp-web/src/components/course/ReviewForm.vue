<script setup lang="ts">
import { reactive, ref } from 'vue'

import type { CreateReviewPayload } from '@/api/review-types'

const emit = defineEmits<{
  submit: [payload: CreateReviewPayload]
}>()

const props = withDefaults(
  defineProps<{
    submitting?: boolean
    disabled?: boolean
  }>(),
  { submitting: false, disabled: false },
)

const form = reactive({ rating: 5, content: '' })
const error = ref('')

function submit(): void {
  if (props.submitting || props.disabled) return
  const content = form.content.trim()
  if (form.rating < 1 || form.rating > 5) {
    error.value = '请选择 1～5 分评分。'
    return
  }
  if (!content) {
    error.value = '请输入评价内容。'
    return
  }
  if (content.length > 500) {
    error.value = '评价内容不能超过 500 字。'
    return
  }
  error.value = ''
  emit('submit', { rating: form.rating, content })
}
</script>

<template>
  <form class="review-form" @submit.prevent="submit">
    <fieldset>
      <legend>评分</legend>
      <label v-for="score in 5" :key="score" class="score-option">
        <input v-model="form.rating" type="radio" name="rating" :value="score" :disabled="disabled || submitting" />
        {{ score }} 分
      </label>
    </fieldset>

    <label for="review-content">评价内容</label>
    <textarea
      id="review-content"
      v-model="form.content"
      name="content"
      maxlength="500"
      rows="4"
      placeholder="请输入 1～500 字评价"
      :disabled="disabled || submitting"
    />
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <button type="submit" class="primary" :disabled="disabled || submitting">
      {{ submitting ? '正在提交' : '提交评价' }}
    </button>
  </form>
</template>

<style scoped>
.review-form {
  display: grid;
  gap: 10px;
}

fieldset {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  border: 0;
  padding: 0;
}

legend {
  margin-bottom: 6px;
  font-weight: 600;
}

.score-option {
  display: flex;
  align-items: center;
  gap: 4px;
}

textarea {
  width: 100%;
  padding: 8px 10px;
  border: 1px solid #d1d5db;
  border-radius: 6px;
  resize: vertical;
}

.error {
  margin: 0;
  color: #b91c1c;
}

.primary {
  justify-self: start;
  padding: 8px 14px;
  border: 0;
  border-radius: 6px;
  background: #409eff;
  color: #fff;
  cursor: pointer;
}

.primary:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
</style>
