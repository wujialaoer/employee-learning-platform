<script setup lang="ts">
import { nextTick, ref } from 'vue'

import {
  SUMMARY_MAX_LENGTH,
  TITLE_MAX_LENGTH,
  UUID_LENGTH,
} from '@/api/management/courses'
import type {
  CategoryData,
  CourseFormValue,
  CreateCoursePayload,
  UpdateCoursePayload,
} from '@/api/management/types'

const props = withDefaults(
  defineProps<{
    modelValue: CourseFormValue
    categories: CategoryData[]
    mode: 'create' | 'edit'
    version?: number
    submitting: boolean
    allowLecturerAssignment?: boolean
  }>(),
  { version: 0, allowLecturerAssignment: false },
)

const emit = defineEmits<{
  'update:modelValue': [value: CourseFormValue]
  submit: [payload: CreateCoursePayload | UpdateCoursePayload]
}>()

const titleInput = ref<{ focus: () => void } | null>(null)
const categoryInput = ref<{ focus: () => void } | null>(null)
const summaryInput = ref<{ focus: () => void } | null>(null)
const lecturerInput = ref<{ focus: () => void } | null>(null)
const errors = ref<Record<string, string>>({})

function updateField<K extends keyof CourseFormValue>(key: K, value: CourseFormValue[K]): void {
  emit('update:modelValue', { ...props.modelValue, [key]: value })
}

async function submit(): Promise<void> {
  if (props.submitting) return
  const nextErrors: Record<string, string> = {}
  const title = props.modelValue.title.trim()
  const summary = props.modelValue.summary.trim()
  const lecturerId = props.modelValue.lecturerId.trim()

  if (!title) nextErrors.title = '请输入课程标题。'
  else if (title.length > TITLE_MAX_LENGTH) nextErrors.title = `课程标题不能超过 ${TITLE_MAX_LENGTH} 个字符。`
  if (!props.modelValue.categoryId) nextErrors.categoryId = '请选择课程分类。'
  if (!summary) nextErrors.summary = '请输入课程简介。'
  else if (summary.length > SUMMARY_MAX_LENGTH) nextErrors.summary = `课程简介不能超过 ${SUMMARY_MAX_LENGTH} 个字符。`
  if (props.allowLecturerAssignment) {
    if (!lecturerId) nextErrors.lecturerId = '管理员创建或改派课程时必须指定讲师。'
    else if (lecturerId.length !== UUID_LENGTH) nextErrors.lecturerId = '讲师账号 ID 必须为 36 个字符。'
  }

  errors.value = nextErrors
  const first = Object.keys(nextErrors)[0]
  if (first) {
    await nextTick()
    if (first === 'title') titleInput.value?.focus()
    else if (first === 'categoryId') categoryInput.value?.focus()
    else if (first === 'summary') summaryInput.value?.focus()
    else if (first === 'lecturerId') lecturerInput.value?.focus()
    return
  }

  const base = {
    title,
    categoryId: props.modelValue.categoryId,
    summary,
    sensitivity: props.modelValue.sensitivity,
  }
  if (props.mode === 'create') {
    const payload: CreateCoursePayload = { ...base }
    if (props.allowLecturerAssignment) payload.lecturerId = lecturerId
    emit('submit', payload)
  } else {
    const payload: UpdateCoursePayload = { ...base, version: props.version }
    if (props.allowLecturerAssignment) payload.lecturerId = lecturerId
    emit('submit', payload)
  }
}
</script>

<template>
  <el-form label-position="top" @submit.prevent="submit">
    <div class="form-row">
      <el-form-item label="课程标题" :error="errors.title">
        <el-input
          id="course-title"
          ref="titleInput"
          :model-value="modelValue.title"
          name="title"
          :maxlength="TITLE_MAX_LENGTH"
          placeholder="请输入课程标题"
          :disabled="submitting"
          @input="updateField('title', $event)"
        />
      </el-form-item>

      <el-form-item label="课程分类" :error="errors.categoryId">
        <el-select
          id="course-category"
          ref="categoryInput"
          :model-value="modelValue.categoryId"
          name="categoryId"
          placeholder="请选择课程分类"
          :disabled="submitting"
          class="full-width"
          @change="updateField('categoryId', $event)"
        >
          <el-option
            v-for="category in categories"
            :key="category.id"
            :label="`${category.name}${category.enabled ? '' : '（已停用）'}`"
            :value="category.id"
            :disabled="!category.enabled && category.id !== modelValue.categoryId"
          />
        </el-select>
      </el-form-item>
    </div>

    <el-form-item label="课程简介" :error="errors.summary">
      <el-input
        id="course-summary"
        ref="summaryInput"
        :model-value="modelValue.summary"
        name="summary"
        type="textarea"
        :rows="6"
        :maxlength="SUMMARY_MAX_LENGTH"
        show-word-limit
        placeholder="请输入课程简介"
        :disabled="submitting"
        @input="updateField('summary', $event)"
      />
    </el-form-item>

    <el-form-item label="课程敏感性">
      <el-radio-group
        :model-value="modelValue.sensitivity"
        :disabled="submitting"
        @change="updateField('sensitivity', $event)"
      >
        <el-radio value="NORMAL">普通</el-radio>
        <el-radio value="SENSITIVE">敏感</el-radio>
      </el-radio-group>
    </el-form-item>

    <el-form-item v-if="allowLecturerAssignment" label="讲师账号 ID" :error="errors.lecturerId">
      <el-input
        id="course-lecturer-id"
        ref="lecturerInput"
        :model-value="modelValue.lecturerId"
        name="lecturerId"
        :maxlength="UUID_LENGTH"
        placeholder="请输入具备讲师角色的启用账号 ID"
        :disabled="submitting"
        @input="updateField('lecturerId', $event)"
      />
    </el-form-item>

    <p v-if="Object.keys(errors).length" class="form-error" role="alert" aria-live="assertive">
      请先修正表单中的错误。
    </p>

    <el-button type="primary" native-type="submit" :loading="submitting" :disabled="submitting">
      {{ submitting ? '正在保存' : mode === 'create' ? '创建课程' : '保存课程' }}
    </el-button>
  </el-form>
</template>

<style scoped>
.form-row {
  display: grid;
  grid-template-columns: minmax(0, 1.4fr) minmax(220px, 0.8fr);
  gap: 18px;
}

.full-width {
  width: 100%;
}

.form-error {
  margin: 0 0 14px;
  padding: 10px 12px;
  border: 1px solid #fecaca;
  border-radius: 10px;
  background: #fef2f2;
  color: #b91c1c;
  font-size: 13px;
}

@media (max-width: 720px) {
  .form-row {
    grid-template-columns: 1fr;
    gap: 0;
  }
}
</style>
