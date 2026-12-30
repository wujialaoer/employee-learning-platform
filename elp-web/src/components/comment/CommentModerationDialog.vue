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
const label = computed(() => (props.action === 'HIDE' ? '隐藏评论' : '恢复评论'))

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
  <el-form class="moderation-dialog" label-position="top" @submit.prevent="submit">
    <p class="ui-note info">
      {{ action === 'HIDE'
        ? '隐藏后该评价及其下多层回复仅管理端可见，不进入公开列表，且该用户在本课程的评分不计入平均评分；不物理删除，处置记录只追加。'
        : '恢复后该评价及其下回复重新进入公开列表，且该用户评分重新计入平均评分，处置记录只追加。' }}
    </p>
    <p class="moderation-version">处置版本：v{{ version }}</p>
    <el-form-item label="处置原因（必填）">
      <el-input
        id="moderation-reason"
        v-model="reason"
        type="textarea"
        :rows="3"
        maxlength="1000"
        show-word-limit
        placeholder="填写处置原因，将写入只追加的处置记录"
        :disabled="submitting"
      />
    </el-form-item>
    <el-checkbox v-model="confirmed" class="confirm" :disabled="submitting">
      确认{{ label }}，并理解该操作会立即更新公开评论列表与课程评分统计。
    </el-checkbox>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <div class="actions">
      <el-button
        :type="action === 'HIDE' ? 'danger' : 'primary'"
        :loading="submitting"
        :disabled="submitting"
        @click="submit"
      >
        {{ submitting ? '正在提交' : label }}
      </el-button>
      <el-button :disabled="submitting" @click="emit('cancel')">取消</el-button>
    </div>
  </el-form>
</template>

<style scoped>
.moderation-dialog {
  display: grid;
  gap: 16px;
}

.moderation-dialog .ui-note {
  margin: 0;
  line-height: 1.6;
}

.moderation-version {
  margin: 0;
  color: var(--elp-muted);
  font-size: 13px;
}

.confirm {
  min-height: 32px;
}

.confirm :deep(.el-checkbox__label) {
  line-height: 1.6;
  white-space: normal;
}

.error {
  margin: 0;
  color: var(--elp-danger);
  font-size: 13px;
  line-height: 1.6;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 4px;
  padding-top: 18px;
  border-top: 1px solid var(--elp-border);
}
</style>
