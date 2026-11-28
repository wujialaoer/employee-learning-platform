<script setup lang="ts">
import { isAxiosError } from 'axios'
import { onBeforeUnmount, ref, watch } from 'vue'

import { askAiQuestion, type AiQuestionData } from '@/api/ai'
import { ApiError } from '@/api/client'

const MAX_QUESTION_LENGTH = 4000
const DEFAULT_DISCLAIMER = 'AI 生成内容仅供参考'

const props = defineProps<{
  modelValue: boolean
  courseId: string
  courseTitle: string
}>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()

const question = ref('')
const submittedQuestion = ref('')
const result = ref<AiQuestionData | null>(null)
const submitting = ref(false)
const aiDisabled = ref(false)
const validationMessage = ref('')
const errorMessage = ref('')
let requestToken = 0

function resetConversation(): void {
  requestToken += 1
  question.value = ''
  submittedQuestion.value = ''
  result.value = null
  submitting.value = false
  validationMessage.value = ''
  errorMessage.value = ''
}

function resetState(): void {
  resetConversation()
  aiDisabled.value = false
}

function close(): void {
  emit('update:modelValue', false)
}

function formatStartSec(value: number): string {
  const minutes = Math.floor(value / 60).toString().padStart(2, '0')
  const seconds = (value % 60).toString().padStart(2, '0')
  return `${minutes}:${seconds}`
}

function describeError(error: unknown): string {
  if (error instanceof ApiError) {
    switch (error.code) {
      case 'AI_ASSISTANCE_DISABLED':
        return '本课程为敏感课程，已禁用 AI 辅助。'
      case 'AI_SERVICE_UNAVAILABLE':
        return 'AI 服务暂时不可用，请稍后重试。'
      case 'RATE_LIMITED':
        return '提问过于频繁，请稍后重试。'
      case 'FORBIDDEN':
        return '当前课程暂不可使用 AI 辅助。'
      default:
        return 'AI 问答暂时失败，请稍后重试。'
    }
  }
  if (isAxiosError(error)) {
    if (error.code === 'ECONNABORTED') return 'AI 问答请求超时，请稍后重试。'
    if (!error.response) return '网络连接失败，请检查网络后重试。'
    return 'AI 问答请求失败，请稍后重试。'
  }
  return 'AI 问答暂时失败，请稍后重试。'
}

async function submit(): Promise<void> {
  if (submitting.value || aiDisabled.value || !props.courseId) return
  const normalized = question.value.trim()
  if (!normalized) {
    validationMessage.value = '请输入问题。'
    return
  }
  if (normalized.length > MAX_QUESTION_LENGTH) {
    validationMessage.value = `问题不能超过 ${MAX_QUESTION_LENGTH} 字。`
    return
  }

  const token = ++requestToken
  const courseId = props.courseId
  validationMessage.value = ''
  errorMessage.value = ''
  submittedQuestion.value = ''
  result.value = null
  submitting.value = true
  try {
    const data = await askAiQuestion(courseId, { question: normalized })
    if (token !== requestToken || courseId !== props.courseId) return
    submittedQuestion.value = normalized
    result.value = data
    question.value = ''
  } catch (error) {
    if (token !== requestToken || courseId !== props.courseId) return
    if (error instanceof ApiError && error.code === 'AI_ASSISTANCE_DISABLED') aiDisabled.value = true
    errorMessage.value = describeError(error)
  } finally {
    if (token === requestToken && courseId === props.courseId) submitting.value = false
  }
}

watch(() => props.courseId, resetState)
watch(() => props.modelValue, (open) => {
  if (!open) resetConversation()
})
onBeforeUnmount(() => {
  requestToken += 1
})
</script>

<template>
  <el-drawer
    :model-value="modelValue"
    title="实时 AI 问答"
    :size="560"
    append-to-body
    :close-on-click-modal="false"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div class="ai-drawer-content">
      <p class="course-scope">{{ courseTitle }} · 问答范围仅限当前课程</p>
      <p v-if="!courseId" class="error" role="alert">课程信息不可用，请关闭后重新进入学习页。</p>

      <form class="ai-question-form" :aria-busy="submitting ? 'true' : undefined" @submit.prevent="submit">
        <label for="ai-question-input">你的问题</label>
        <textarea
          id="ai-question-input"
          v-model="question"
          name="question"
          rows="5"
          :maxlength="MAX_QUESTION_LENGTH"
          placeholder="例如：请解释本章的核心概念"
          :disabled="submitting || aiDisabled || !courseId"
          :aria-invalid="validationMessage ? 'true' : undefined"
          :aria-describedby="validationMessage ? 'ai-question-error' : 'ai-question-hint'"
        />
        <p id="ai-question-hint" class="hint">最多 {{ MAX_QUESTION_LENGTH }} 字；问题与回答均按纯文本展示。</p>
        <p v-if="validationMessage" id="ai-question-error" class="error" role="alert">{{ validationMessage }}</p>
        <div class="actions">
          <el-button
            type="primary"
            native-type="submit"
            :loading="submitting"
            :disabled="submitting || aiDisabled || !courseId"
          >{{ submitting ? '正在回答' : aiDisabled ? 'AI 辅助已禁用' : '提交问题' }}</el-button>
          <el-button :disabled="submitting" @click="close">关闭</el-button>
        </div>
        <p v-if="submitting" class="submitting" role="status" aria-live="polite">正在生成回答，视频播放可继续……</p>
      </form>

      <p v-if="errorMessage" class="error" role="alert">{{ errorMessage }}</p>

      <section v-if="result" id="ai-question-result" class="ai-result" aria-labelledby="ai-answer-title" aria-live="polite">
        <h3>你的问题</h3>
        <p class="question-text">{{ submittedQuestion }}</p>
        <p v-if="result.degraded" class="degraded" role="status">当前使用课程检索或预置问答生成降级回答。</p>
        <h3 id="ai-answer-title">回答</h3>
        <p class="answer">{{ result.answer }}</p>
        <template v-if="result.citations.length > 0">
          <h3>来源引用</h3>
          <ol class="citation-list">
            <li v-for="(citation, index) in result.citations" :key="`${citation.chapterId}:${citation.videoId}:${citation.startSec}:${index}`">
              <p class="citation-title">{{ citation.title }}</p>
              <p class="citation-meta">
                章节 ID：{{ citation.chapterId }} · 视频 ID：{{ citation.videoId }} · 视频起点：{{ formatStartSec(citation.startSec) }}
              </p>
            </li>
          </ol>
        </template>
        <p v-else class="hint">暂无可引用的课程来源。</p>
        <p class="disclaimer">{{ result.disclaimer || DEFAULT_DISCLAIMER }}</p>
      </section>
      <p v-else class="disclaimer">{{ DEFAULT_DISCLAIMER }}</p>
    </div>
  </el-drawer>
</template>

<style scoped>
.ai-drawer-content { display: grid; gap: 14px; }
.course-scope, .hint, .submitting, .disclaimer { margin: 0; color: #6b7280; font-size: 13px; }
.ai-question-form { display: grid; gap: 10px; }
.ai-question-form label { font-weight: 600; }
textarea { width: 100%; box-sizing: border-box; padding: 10px 12px; border: 1px solid #d1d5db; border-radius: 6px; resize: vertical; font: inherit; }
textarea:focus-visible { outline: 2px solid #409eff; outline-offset: 2px; }
textarea:disabled { background: #f3f4f6; }
.actions { display: flex; gap: 10px; }
.error { margin: 0; color: #b91c1c; }
.ai-result { display: grid; gap: 10px; padding-top: 14px; border-top: 1px solid #e5e7eb; }
.ai-result h3 { margin: 0; font-size: 16px; }
.question-text, .answer, .citation-title, .citation-meta { margin: 0; white-space: pre-wrap; overflow-wrap: anywhere; }
.answer { line-height: 1.7; }
.degraded { margin: 0; padding: 10px 12px; border-radius: 6px; background: #fef6e7; color: #92400e; }
.citation-list { display: grid; gap: 10px; margin: 0; padding-left: 24px; }
.citation-list li { padding: 10px 12px; border: 1px solid #e5e7eb; border-radius: 6px; background: #fff; }
.citation-title { font-weight: 600; }
.citation-meta { margin-top: 4px; color: #6b7280; font-size: 12px; }
.disclaimer { padding-top: 4px; }
</style>
