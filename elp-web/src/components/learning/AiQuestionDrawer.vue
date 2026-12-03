<script setup lang="ts">
import { isAxiosError } from 'axios'
import { computed, onBeforeUnmount, ref, watch } from 'vue'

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

const sendLabel = computed(() => {
  if (submitting.value) return '正在回答'
  if (aiDisabled.value) return 'AI 辅助已禁用'
  return '提交问题'
})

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
    class="ai-chat-drawer"
    title="实时 AI 问答"
    :size="380"
    append-to-body
    modal-class="elp-transparent-modal"
    :show-close="false"
    :close-on-click-modal="true"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <template #header>
      <div class="ai-chat-header">
        <div class="ai-header-avatar" aria-hidden="true">AI</div>
        <div class="ai-header-copy">
          <strong>课程 AI 助手</strong>
          <span>{{ courseTitle }} · 问答范围仅限当前课程</span>
        </div>
        <button type="button" class="ai-close-button" aria-label="关闭 AI 问答" @click="close">
          <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="m6 6 12 12M18 6 6 18" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
          </svg>
        </button>
      </div>
    </template>

    <div class="ai-drawer-content">
      <p v-if="!courseId" class="error" role="alert">课程信息不可用，请关闭后重新进入学习页。</p>

      <section v-if="result" id="ai-question-result" class="ai-result" aria-labelledby="ai-answer-title" aria-live="polite">
        <div class="ai-message ai-message--user">
          <span class="message-label">你的问题</span>
          <p class="question-text">{{ submittedQuestion }}</p>
        </div>
        <div class="ai-message ai-message--answer">
          <span class="message-label">AI 回答</span>
          <p v-if="result.degraded" class="degraded" role="status">当前使用课程检索或预置问答生成降级回答。</p>
          <p class="answer">{{ result.answer }}</p>
          <template v-if="result.citations.length > 0">
            <h3 id="ai-answer-title">来源引用</h3>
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
        </div>
      </section>

      <div v-else class="ai-welcome">
        <div class="ai-welcome-icon" aria-hidden="true">AI</div>
        <h3>有什么想了解的？</h3>
        <p>围绕当前课程提问，我会尽量给出答案和来源。</p>
      </div>

      <p v-if="errorMessage" class="error" role="alert">{{ errorMessage }}</p>
      <p v-if="!result" class="disclaimer">{{ DEFAULT_DISCLAIMER }}</p>
    </div>

    <template #footer>
      <form class="ai-question-form ai-composer" :aria-busy="submitting ? 'true' : undefined" @submit.prevent="submit">
        <label class="sr-only" for="ai-question-input">你的问题</label>
        <div class="composer-row">
          <textarea
            id="ai-question-input"
            v-model="question"
            name="question"
            rows="2"
            :maxlength="MAX_QUESTION_LENGTH"
            placeholder="输入您的问题..."
            :disabled="submitting || aiDisabled || !courseId"
            :aria-invalid="validationMessage ? 'true' : undefined"
            :aria-describedby="validationMessage ? 'ai-question-error' : 'ai-question-hint'"
            @keydown.enter.exact.prevent="submit"
          />
          <button
            type="submit"
            class="ai-send-button"
            :disabled="submitting || aiDisabled || !courseId"
            :aria-label="sendLabel"
            :title="sendLabel"
          >
            <span v-if="submitting" class="send-loading" aria-hidden="true">…</span>
            <svg v-else viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="m4 4 17 8-17 8 3-8-3-8Z" fill="currentColor" />
              <path d="M7 12h13" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
          </button>
        </div>
        <div class="composer-meta">
          <p id="ai-question-hint" class="hint">最多 {{ MAX_QUESTION_LENGTH }} 字；问题与回答均按纯文本展示。</p>
          <p v-if="submitting" class="submitting" role="status" aria-live="polite">正在生成回答，视频继续播放；点击左侧区域可收起面板。</p>
        </div>
        <p v-if="validationMessage" id="ai-question-error" class="error" role="alert">{{ validationMessage }}</p>
      </form>
    </template>
  </el-drawer>
</template>

<style scoped>
.ai-chat-drawer {
  max-width: 100vw !important;
  box-shadow: -18px 0 48px rgb(15 23 42 / 18%);
}

.ai-chat-drawer :deep(.el-drawer__header) {
  margin: 0;
  padding: 0;
  background: linear-gradient(135deg, #f05252, #dc2626);
  color: #fff;
}

.ai-chat-drawer :deep(.el-drawer__body) {
  padding: 0;
  background: #f8fafc;
}

.ai-chat-drawer :deep(.el-drawer__footer) {
  padding: 16px 20px 20px;
  border-top: 1px solid #e5e7eb;
  background: #fff;
}

.ai-chat-header {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 18px 20px;
}

.ai-header-avatar,
.ai-welcome-icon {
  display: grid;
  flex: 0 0 auto;
  place-items: center;
  border-radius: 50%;
  background: rgb(255 255 255 / 18%);
  color: #fff;
  font-weight: 800;
}

.ai-header-avatar {
  width: 42px;
  height: 42px;
  font-size: 13px;
}

.ai-header-copy {
  display: grid;
  flex: 1 1 auto;
  gap: 3px;
  min-width: 0;
}

.ai-header-copy strong {
  font-size: 16px;
}

.ai-header-copy span {
  overflow: hidden;
  width: fit-content;
  max-width: 100%;
  padding: 2px 8px;
  border-radius: 999px;
  background: rgb(255 255 255 / 14%);
  color: #fff;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.5;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ai-close-button {
  display: grid;
  flex: 0 0 auto;
  width: 36px;
  height: 36px;
  padding: 0;
  place-items: center;
  border: 0;
  border-radius: 50%;
  background: rgb(255 255 255 / 16%);
  color: #fff;
  cursor: pointer;
}

.ai-close-button:hover {
  background: rgb(255 255 255 / 26%);
}

.ai-close-button:focus-visible {
  outline: 3px solid rgb(255 255 255 / 70%);
  outline-offset: 2px;
}

.ai-close-button svg {
  width: 18px;
  height: 18px;
}

.ai-drawer-content {
  display: grid;
  gap: 14px;
  min-height: 100%;
  padding: 20px 18px;
  align-content: start;
}

.ai-welcome {
  display: grid;
  justify-items: center;
  gap: 10px;
  padding: 42px 8px;
  text-align: center;
}

.ai-welcome-icon {
  width: 58px;
  height: 58px;
  background: linear-gradient(135deg, #f05252, #dc2626);
  box-shadow: 0 14px 30px rgb(220 38 38 / 22%);
  font-size: 17px;
}

.ai-welcome h3 {
  margin: 8px 0 0;
  color: #0f172a;
  font-size: 20px;
}

.ai-welcome p {
  margin: 0;
  color: #64748b;
  font-size: 13px;
}

.ai-message {
  display: grid;
  gap: 7px;
  max-width: 88%;
  padding: 13px 15px;
  border-radius: 16px;
}

.ai-message--user {
  justify-self: end;
  border-bottom-right-radius: 4px;
  background: #fee2e2;
  color: #7f1d1d;
}

.ai-message--answer {
  justify-self: start;
  border: 1px solid #e5e7eb;
  border-bottom-left-radius: 4px;
  background: #fff;
  color: #0f172a;
}

.message-label {
  font-size: 11px;
  font-weight: 700;
  opacity: 0.72;
}

.ai-result {
  display: grid;
  gap: 14px;
}

.ai-result h3 {
  margin: 4px 0 0;
  font-size: 14px;
}

.question-text,
.answer,
.citation-title,
.citation-meta {
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.answer {
  line-height: 1.75;
}

.degraded {
  margin: 0;
  padding: 9px 11px;
  border-radius: 8px;
  background: #fef3c7;
  color: #92400e;
  font-size: 12px;
}

.citation-list {
  display: grid;
  gap: 8px;
  margin: 0;
  padding-left: 20px;
}

.citation-list li {
  padding: 9px 11px;
  border: 1px solid #e5e7eb;
  border-radius: 9px;
  background: #f8fafc;
}

.citation-title {
  font-weight: 600;
}

.citation-meta {
  margin-top: 4px;
  color: #64748b;
  font-size: 11px;
}

.ai-composer {
  display: grid;
  gap: 8px;
}

.composer-row {
  display: flex;
  align-items: flex-end;
  gap: 10px;
  padding: 10px 10px 10px 15px;
  border: 1px solid #fecaca;
  border-radius: 18px;
  background: #fff;
  transition: border-color 0.2s, box-shadow 0.2s;
}

.composer-row:focus-within {
  border-color: #ef4444;
  box-shadow: 0 0 0 3px rgb(239 68 68 / 10%);
}

.composer-row textarea {
  flex: 1 1 auto;
  width: 100%;
  min-height: 44px;
  max-height: 140px;
  padding: 4px 0;
  border: 0;
  outline: 0;
  background: transparent;
  color: #0f172a;
  font: inherit;
  line-height: 1.6;
  resize: none;
}

.composer-row textarea::placeholder {
  color: #94a3b8;
}

.composer-row textarea:disabled {
  background: transparent;
}

.ai-send-button {
  display: grid;
  flex: 0 0 auto;
  width: 42px;
  height: 42px;
  padding: 0;
  place-items: center;
  border: 0;
  border-radius: 50%;
  background: #ef4444;
  color: #fff;
  cursor: pointer;
  transition: background 0.2s, transform 0.2s;
}

.ai-send-button:hover:not(:disabled) {
  background: #dc2626;
  transform: translateY(-1px);
}

.ai-send-button:focus-visible {
  outline: 3px solid rgb(239 68 68 / 25%);
  outline-offset: 2px;
}

.ai-send-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.ai-send-button svg {
  width: 20px;
  height: 20px;
}

.send-loading {
  font-size: 22px;
  line-height: 1;
}

.composer-meta {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 4px 12px;
}

.hint,
.submitting,
.disclaimer {
  margin: 0;
  color: #64748b;
  font-size: 12px;
}

.submitting {
  color: #dc2626;
}

.error {
  margin: 0;
  color: #b91c1c;
  font-size: 13px;
}

.disclaimer {
  padding-top: 4px;
  text-align: center;
}

@media (max-width: 640px) {
  .ai-chat-header {
    padding: 15px 16px;
  }

  .ai-drawer-content {
    padding: 18px 14px;
  }

  .ai-chat-drawer :deep(.el-drawer__footer) {
    padding: 12px 14px 16px;
  }

  .ai-message {
    max-width: 96%;
  }
}
</style>
