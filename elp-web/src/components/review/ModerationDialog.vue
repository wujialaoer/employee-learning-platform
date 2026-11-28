<script setup lang="ts">
import { computed, ref } from 'vue'

const props = withDefaults(
  defineProps<{
    action: 'HIDE' | 'RESTORE'
    version: number
    submitting?: boolean
  }>(),
  { submitting: false },
)

const emit = defineEmits<{
  submit: [payload: { action: 'HIDE' | 'RESTORE'; reason: string; version: number }]
  cancel: []
}>()

const reason = ref('')
const confirmed = ref(false)
const error = ref('')
const label = computed(() => (props.action === 'HIDE' ? '隐藏评价' : '恢复评价'))

function submit(): void {
  const value = reason.value.trim()
  if (!value) {
    error.value = '请填写处置原因。'
    return
  }
  if (!confirmed.value) {
    error.value = '请确认本次处置操作。'
    return
  }
  error.value = ''
  emit('submit', { action: props.action, reason: value, version: props.version })
}
</script>

<template>
  <section class="moderation-dialog" role="dialog" aria-modal="true" aria-labelledby="moderation-title">
    <h2 id="moderation-title">{{ label }}</h2>
    <p>处置版本：{{ version }}</p>
    <label for="moderation-reason">处置原因</label>
    <textarea
      id="moderation-reason"
      v-model="reason"
      maxlength="1000"
      rows="3"
      :disabled="submitting"
    />
    <label class="confirm">
      <input v-model="confirmed" type="checkbox" :disabled="submitting" />
      确认{{ label }}，并理解该操作会立即影响公开列表与评分。
    </label>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <div class="actions">
      <button type="button" class="danger" :disabled="submitting" @click="submit">
        {{ submitting ? '正在提交' : label }}
      </button>
      <button type="button" :disabled="submitting" @click="emit('cancel')">取消</button>
    </div>
  </section>
</template>

<style scoped>
.moderation-dialog {
  display: grid;
  gap: 10px;
}

.moderation-dialog h2 {
  margin: 0;
}

textarea {
  width: 100%;
  padding: 8px 10px;
  border: 1px solid #d1d5db;
  border-radius: 6px;
  resize: vertical;
}

.confirm {
  display: flex;
  align-items: flex-start;
  gap: 6px;
}

.error {
  margin: 0;
  color: #b91c1c;
}

.actions {
  display: flex;
  gap: 8px;
}

button {
  padding: 7px 12px;
  border: 1px solid #d1d5db;
  border-radius: 6px;
  background: #fff;
  cursor: pointer;
}

.danger {
  border-color: #dc2626;
  background: #dc2626;
  color: #fff;
}

button:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
</style>
