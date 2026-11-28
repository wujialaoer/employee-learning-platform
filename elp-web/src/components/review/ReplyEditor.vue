<script setup lang="ts">
import { ref, watch } from 'vue'

const props = withDefaults(
  defineProps<{
    content: string
    version: number
    submitting?: boolean
  }>(),
  { submitting: false },
)

const emit = defineEmits<{
  save: [payload: { content: string; version: number }]
  cancel: []
}>()

const draft = ref(props.content)
const dirty = ref(false)
const error = ref('')

watch(
  () => props.content,
  (value) => {
    if (!dirty.value) draft.value = value
  },
)

function save(): void {
  const content = draft.value.trim()
  if (!content) {
    error.value = '请输入回复内容。'
    return
  }
  if (content.length > 1000) {
    error.value = '回复内容不能超过 1000 字。'
    return
  }
  error.value = ''
  emit('save', { content, version: props.version })
}
</script>

<template>
  <div class="reply-editor">
    <label :for="`reply-${version}`">讲师回复</label>
    <textarea
      :id="`reply-${version}`"
      v-model="draft"
      maxlength="1000"
      rows="3"
      :disabled="submitting"
      @input="dirty = true"
    />
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <div class="actions">
      <button type="button" class="primary" :disabled="submitting" @click="save">
        {{ submitting ? '正在保存' : '保存回复' }}
      </button>
      <button type="button" :disabled="submitting" @click="emit('cancel')">取消</button>
    </div>
  </div>
</template>

<style scoped>
.reply-editor {
  display: grid;
  gap: 8px;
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

.primary {
  border-color: #409eff;
  background: #409eff;
  color: #fff;
}

button:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
</style>
