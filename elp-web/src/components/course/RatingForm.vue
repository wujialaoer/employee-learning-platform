<script setup lang="ts">
import { reactive, ref, watch } from 'vue'

const props = withDefaults(
  defineProps<{
    initialRating?: number
    submitting?: boolean
    disabled?: boolean
  }>(),
  { initialRating: 0, submitting: false, disabled: false },
)

const emit = defineEmits<{
  submit: [rating: number]
}>()

const form = reactive({ rating: props.initialRating })
const error = ref('')

watch(
  () => props.initialRating,
  (value) => {
    form.rating = value
  },
)

function submit(): void {
  if (props.submitting || props.disabled) return
  if (form.rating < 1 || form.rating > 10) {
    error.value = '请选择 1～10 分评分。'
    return
  }
  error.value = ''
  emit('submit', form.rating)
}
</script>

<template>
  <form class="rating-form" @submit.prevent="submit">
    <fieldset>
      <legend>我的评分</legend>
      <div class="star-options stars">
        <label
          v-for="score in 10"
          :key="score"
          class="score-option"
          :class="{ filled: form.rating >= score }"
        >
          <input
            v-model="form.rating"
            type="radio"
            name="rating"
            :value="score"
            :disabled="disabled || submitting"
            :aria-label="`${score} 分`"
          />
          <span aria-hidden="true">{{ score }}</span>
        </label>
      </div>
    </fieldset>
    <p class="selection">{{ form.rating > 0 ? `已选择 ${form.rating} 分` : '请选择 1～10 分' }}</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <button type="submit" class="primary" :disabled="disabled || submitting">
      {{ submitting ? '正在提交' : '提交评分' }}
    </button>
  </form>
</template>

<style scoped>
.rating-form {
  display: grid;
  gap: 10px;
}

fieldset {
  border: 0;
  padding: 0;
}

legend {
  margin-bottom: 6px;
  font-weight: 600;
}

.star-options {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 4px;
}

.score-option {
  position: relative;
  display: inline-flex;
  width: 26px;
  height: 26px;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--elp-border-control);
  border-radius: var(--elp-radius-sm);
  background: #fff;
  color: var(--elp-muted);
  cursor: pointer;
  font-size: 12px;
  line-height: 1;
}

.score-option.filled {
  border-color: var(--elp-primary);
  background: var(--elp-primary-soft);
  color: var(--elp-primary);
  font-weight: 600;
}

.score-option input {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
}

.score-option:has(input:focus-visible) {
  outline: 3px solid rgb(37 99 235 / 28%);
  outline-offset: 1px;
}

.score-option:has(input:disabled) {
  cursor: not-allowed;
  opacity: 0.6;
}

.selection,
.error {
  margin: 0;
}

.selection {
  color: var(--elp-muted, #64748b);
  font-size: 12px;
}

.error {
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

@media (max-width: 420px) {
  .score-option {
    width: 24px;
    font-size: 12px;
  }
}
</style>
