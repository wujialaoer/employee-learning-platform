<script setup lang="ts">
import { nextTick, ref } from 'vue'

import {
  DISPLAY_NAME_MAX_LENGTH,
  DISPLAY_NAME_MIN_LENGTH,
} from '@/api/profile/profile'
import type { UpdateDisplayNamePayload } from '@/api/profile/types'

const props = withDefaults(
  defineProps<{
    modelValue: string
    version: number
    submitting: boolean
    disabled?: boolean
    latestDisplayName?: string
  }>(),
  { disabled: false, latestDisplayName: '' },
)

const emit = defineEmits<{
  'update:modelValue': [value: string]
  submit: [payload: UpdateDisplayNamePayload]
}>()

const input = ref<{ focus: () => void } | null>(null)
const fieldError = ref('')

async function submit(): Promise<void> {
  if (props.submitting || props.disabled) return
  const displayName = props.modelValue.trim()
  if (displayName.length < DISPLAY_NAME_MIN_LENGTH) {
    fieldError.value = '请输入显示名称。'
  } else if (displayName.length > DISPLAY_NAME_MAX_LENGTH) {
    fieldError.value = `显示名称长度不能超过 ${DISPLAY_NAME_MAX_LENGTH} 个字符。`
  } else {
    fieldError.value = ''
    emit('submit', { displayName, version: props.version })
    return
  }
  await nextTick()
  input.value?.focus()
}
</script>

<template>
  <el-form label-position="top" @submit.prevent="submit">
    <el-form-item label="显示名称" :error="fieldError">
      <el-input
        id="profile-display-name"
        ref="input"
        :model-value="modelValue"
        name="displayName"
        autocomplete="name"
        :maxlength="DISPLAY_NAME_MAX_LENGTH"
        placeholder="请输入显示名称"
        :disabled="disabled || submitting"
        @input="emit('update:modelValue', $event)"
      />
    </el-form-item>

    <p v-if="latestDisplayName && latestDisplayName !== modelValue" class="latest-value" role="note">
      服务端当前显示名称：{{ latestDisplayName }}。页面保留了你的草稿，请确认后再提交。
    </p>

    <el-button
      type="primary"
      native-type="submit"
      :loading="submitting"
      :disabled="disabled || submitting"
    >
      {{ submitting ? '正在保存' : '保存显示名称' }}
    </el-button>
  </el-form>
</template>

<style scoped>
.latest-value {
  margin: 0 0 16px;
  color: #92400e;
  font-size: 13px;
}
</style>
