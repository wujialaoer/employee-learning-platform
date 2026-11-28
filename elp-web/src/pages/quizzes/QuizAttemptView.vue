<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import {
  describeQuizError,
  getQuizAttemptResult,
  getQuizDescription,
  newQuizIdempotencyKey,
  saveQuizAnswers,
  startOrResumeQuizAttempt,
  submitQuizAttempt,
  type LearnerQuizAnswer,
  type LearnerQuizQuestion,
  type QuizAttemptData,
  type QuizDescriptionData,
  type QuizQuestionType,
  type QuizResultData,
} from '@/api/quizzes'
import QuizResultView from '@/components/quiz/QuizResultView.vue'

const route = useRoute()
const router = useRouter()
const attemptId = computed(() => {
  if (typeof route.params.attemptId === 'string') return route.params.attemptId
  return route.path === '/quizzes/attempts/new' ? 'new' : ''
})
const courseId = computed(() => typeof route.query.courseId === 'string' ? route.query.courseId : '')
const isNewAttempt = computed(() => attemptId.value === 'new')

const description = ref<QuizDescriptionData | null>(null)
const attempt = ref<QuizAttemptData | null>(null)
const result = ref<QuizResultData | null>(null)
const answers = ref<Record<string, string[]>>({})
const loading = ref(false)
const starting = ref(false)
const reloading = ref(false)
const saving = ref(false)
const submitting = ref(false)
const submitConfirmOpen = ref(false)
const resumeAvailable = ref(false)
const dirty = ref(false)
const versionConflict = ref(false)
const errorMessage = ref('')
const saveError = ref('')
const statusText = ref('正在加载测验……')
const createKey = ref('')
const submitKey = ref('')
const submitDialog = ref<HTMLElement | null>(null)

let autoSaveTimer: ReturnType<typeof setTimeout> | null = null
let saveInFlight: Promise<boolean> | null = null
let answerRevision = 0
let loadToken = 0
let skipNextRouteLoad = false

const typeLabels: Record<QuizQuestionType, string> = {
  SINGLE_CHOICE: '单选题',
  MULTIPLE_CHOICE: '多选题',
  TRUE_FALSE: '判断题',
}

const questions = computed(() => [...(attempt.value?.questions ?? [])].sort((a, b) => a.sortOrder - b.sortOrder))
const answeredCount = computed(() => Object.values(answers.value).filter((optionIds) => optionIds.length > 0).length)
const unansweredCount = computed(() => Math.max(0, questions.value.length - answeredCount.value))

function formatDateTime(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
  }).format(date)
}

function clearAutoSave(): void {
  if (autoSaveTimer) clearTimeout(autoSaveTimer)
  autoSaveTimer = null
}

function answersFromAttempt(data: QuizAttemptData): Record<string, string[]> {
  const snapshot: Record<string, string[]> = {}
  for (const question of data.questions) snapshot[question.id] = []
  for (const answer of data.answers) snapshot[answer.questionId] = [...answer.optionIds]
  return snapshot
}

function resetAttemptState(): void {
  clearAutoSave()
  description.value = null
  attempt.value = null
  result.value = null
  answers.value = {}
  starting.value = false
  reloading.value = false
  saving.value = false
  submitting.value = false
  submitConfirmOpen.value = false
  resumeAvailable.value = false
  dirty.value = false
  versionConflict.value = false
  errorMessage.value = ''
  saveError.value = ''
  createKey.value = ''
  submitKey.value = ''
  saveInFlight = null
  answerRevision += 1
}

async function showResult(value: QuizResultData): Promise<void> {
  clearAutoSave()
  result.value = value
  attempt.value = null
  description.value = null
  answers.value = {}
  dirty.value = false
  versionConflict.value = false
  saveError.value = ''
  submitConfirmOpen.value = false
  createKey.value = ''
  submitKey.value = ''
  statusText.value = '测验结果已加载。'
}

async function loadResultById(id: string): Promise<void> {
  const value = await getQuizAttemptResult(id)
  await showResult(value)
}

async function loadPage(): Promise<void> {
  const token = ++loadToken
  resetAttemptState()
  loading.value = true
  statusText.value = '正在加载测验……'
  try {
    if (isNewAttempt.value) {
      if (!courseId.value) throw new ApiError('缺少课程 ID，请从测验中心或课程页进入。', 'INVALID_REQUEST')
      description.value = await getQuizDescription(courseId.value)
      statusText.value = '测验说明已加载。'
      return
    }
    if (!attemptId.value) throw new ApiError('缺少作答记录 ID。', 'INVALID_REQUEST')
    try {
      const value = await getQuizAttemptResult(attemptId.value)
      if (token !== loadToken) return
      await showResult(value)
    } catch (error) {
      if (token !== loadToken) return
      if (error instanceof ApiError && error.code === 'ATTEMPT_NOT_SUBMITTED' && courseId.value) {
        resumeAvailable.value = true
        errorMessage.value = describeQuizError(error).message
        statusText.value = '发现尚未交卷的作答记录。'
        return
      }
      throw error
    }
  } catch (error) {
    if (token !== loadToken) return
    errorMessage.value = describeQuizError(error).message
    statusText.value = '测验加载失败，请重试。'
  } finally {
    if (token === loadToken) loading.value = false
  }
}

function applyAttempt(data: QuizAttemptData, preserveDraft = false): void {
  const draft = preserveDraft && dirty.value ? { ...answers.value } : null
  attempt.value = data
  if (draft) {
    answers.value = draft
    dirty.value = true
  } else {
    answers.value = answersFromAttempt(data)
    dirty.value = false
  }
  versionConflict.value = false
  saveError.value = ''
  errorMessage.value = ''
  resumeAvailable.value = false
  description.value = null
  statusText.value = draft
    ? '已加载最新作答版本，本地未保存答案已保留，请检查后再次保存。'
    : data.status === 'IN_PROGRESS'
      ? '已恢复作答，答案已加载。'
      : '作答已开始。'
}

async function startAttempt(): Promise<boolean> {
  if (starting.value || !courseId.value) return false
  if (!createKey.value) createKey.value = newQuizIdempotencyKey()
  starting.value = true
  errorMessage.value = ''
  statusText.value = '正在开始或恢复作答……'
  try {
    const data = await startOrResumeQuizAttempt(courseId.value, createKey.value)
    createKey.value = ''
    if (data.status === 'SUBMITTED') {
      await loadResultById(data.attemptId)
      return true
    }
    applyAttempt(data)
    return true
  } catch (error) {
    const display = describeQuizError(error)
    errorMessage.value = display.message
    statusText.value = '开始或恢复作答失败，可手动重试。'
    if (display.code === 'IDEMPOTENCY_CONFLICT') createKey.value = ''
    return false
  } finally {
    starting.value = false
  }
}

async function reloadLatestAttempt(): Promise<void> {
  if (reloading.value || !courseId.value) return
  reloading.value = true
  createKey.value = newQuizIdempotencyKey()
  errorMessage.value = ''
  try {
    const data = await startOrResumeQuizAttempt(courseId.value, createKey.value)
    createKey.value = ''
    if (data.status === 'SUBMITTED') {
      await loadResultById(data.attemptId)
      return
    }
    applyAttempt(data, true)
  } catch (error) {
    errorMessage.value = describeQuizError(error).message
    statusText.value = '最新作答加载失败，请重试。'
  } finally {
    reloading.value = false
  }
}

async function retake(): Promise<void> {
  if (starting.value || !courseId.value) return
  resetAttemptState()
  const started = await startAttempt()
  if (!started) return
  if (!isNewAttempt.value) {
    skipNextRouteLoad = true
    await router.replace({ path: '/quizzes/attempts/new', query: { courseId: courseId.value } })
  }
}

function answerSnapshot(): LearnerQuizAnswer[] {
  return questions.value.map((question) => ({
    questionId: question.id,
    optionIds: [...(answers.value[question.id] ?? [])],
  }))
}

function scheduleAutoSave(): void {
  clearAutoSave()
  if (!dirty.value || versionConflict.value || submitting.value || saving.value) return
  autoSaveTimer = setTimeout(() => { void persistAnswers(true) }, 900)
}

function selectOption(question: LearnerQuizQuestion, optionId: string): void {
  if (!attempt.value || submitting.value || attempt.value.status === 'SUBMITTED') return
  const current = answers.value[question.id] ?? []
  if (question.type === 'MULTIPLE_CHOICE') {
    answers.value = {
      ...answers.value,
      [question.id]: current.includes(optionId)
        ? current.filter((id) => id !== optionId)
        : [...current, optionId],
    }
  } else {
    answers.value = { ...answers.value, [question.id]: [optionId] }
  }
  dirty.value = true
  answerRevision += 1
  saveError.value = ''
  statusText.value = '答案已修改，正在等待自动保存。'
  scheduleAutoSave()
}

function persistAnswers(silent = false): Promise<boolean> {
  if (saveInFlight) return saveInFlight
  const current = attempt.value
  if (!current || current.status === 'SUBMITTED' || versionConflict.value) return Promise.resolve(false)
  clearAutoSave()
  const revision = answerRevision
  const operationToken = loadToken
  const operationAttemptId = current.attemptId
  let followUpSave = false
  const operation = (async (): Promise<boolean> => {
    saving.value = true
    if (!silent) statusText.value = '正在保存完整答案快照……'
    try {
      const data = await saveQuizAnswers(current.attemptId, {
        version: current.version,
        answers: answerSnapshot(),
      })
      if (operationToken !== loadToken || attempt.value?.attemptId !== operationAttemptId) return false
      attempt.value = data
      if (revision === answerRevision) {
        answers.value = answersFromAttempt(data)
        dirty.value = false
        saveError.value = ''
        statusText.value = '答案已保存。'
      } else {
        dirty.value = true
        followUpSave = true
        statusText.value = '答案已保存，另有修改等待保存。'
      }
      return true
    } catch (error) {
      if (operationToken !== loadToken || attempt.value?.attemptId !== operationAttemptId) return false
      dirty.value = true
      const display = describeQuizError(error)
      saveError.value = display.message
      if (display.code === 'VERSION_CONFLICT') versionConflict.value = true
      if (display.code === 'ATTEMPT_ALREADY_SUBMITTED') {
        try {
          await loadResultById(current.attemptId)
        } catch {
          statusText.value = '作答已经交卷，请重新加载结果。'
        }
      } else {
        statusText.value = '答案保存失败，草稿已保留，可手动重试。'
      }
      return false
    } finally {
      if (operationToken === loadToken && saveInFlight === operation) {
        saving.value = false
        saveInFlight = null
      }
      if (followUpSave && operationToken === loadToken) scheduleAutoSave()
    }
  })()
  saveInFlight = operation
  return operation
}

async function flushAnswers(): Promise<boolean> {
  if (saveInFlight) {
    const saved = await saveInFlight
    if (!saved) return false
  }
  while (dirty.value) {
    if (versionConflict.value) return false
    const saved = await persistAnswers()
    if (!saved) return false
  }
  return true
}

function requestSubmit(): void {
  if (!attempt.value || submitting.value || saving.value || versionConflict.value) return
  if (unansweredCount.value > 0) {
    submitConfirmOpen.value = true
    void nextTick(() => submitDialog.value?.querySelector<HTMLButtonElement>('button')?.focus())
    return
  }
  void confirmSubmit()
}

async function confirmSubmit(): Promise<void> {
  submitConfirmOpen.value = false
  const current = attempt.value
  if (!current || submitting.value) return
  submitting.value = true
  errorMessage.value = ''
  try {
    if (!await flushAnswers()) {
      statusText.value = versionConflict.value ? '版本已变化，请重新加载最新作答。' : '答案尚未保存，请重试。'
      return
    }
    const latest = attempt.value
    if (!latest) return
    if (!submitKey.value) submitKey.value = newQuizIdempotencyKey()
    const value = await submitQuizAttempt(latest.attemptId, { version: latest.version }, submitKey.value)
    await showResult(value)
    if (route.params.attemptId !== value.attemptId) {
      skipNextRouteLoad = true
      await router.replace({
        path: `/quizzes/attempts/${encodeURIComponent(value.attemptId)}`,
        query: courseId.value ? { courseId: courseId.value } : {},
      })
    }
  } catch (error) {
    const display = describeQuizError(error)
    errorMessage.value = display.message
    if (display.code === 'VERSION_CONFLICT') {
      versionConflict.value = true
      statusText.value = '作答版本已变化，请重新加载最新版本后再交卷。'
    } else if (display.code === 'ATTEMPT_ALREADY_SUBMITTED') {
      try {
        await loadResultById(current.attemptId)
      } catch {
        statusText.value = '作答已经交卷，请重新加载结果。'
      }
    } else if (display.code === 'IDEMPOTENCY_CONFLICT') {
      submitKey.value = ''
      statusText.value = '交卷幂等键冲突，请重新确认交卷。'
    } else {
      statusText.value = '交卷失败，可手动重试；重试会复用同一幂等键。'
    }
  } finally {
    submitting.value = false
  }
}

function backToCenter(): void {
  void router.push('/quizzes')
}

function backToCourse(): void {
  if (courseId.value) void router.push(`/courses/${encodeURIComponent(courseId.value)}`)
  else backToCenter()
}

watch([attemptId, courseId], () => {
  if (skipNextRouteLoad) {
    skipNextRouteLoad = false
    return
  }
  void loadPage()
}, { immediate: true })

onBeforeUnmount(() => {
  loadToken += 1
  clearAutoSave()
})
</script>

<template>
  <main class="page-stack attempt-page">
    <div class="page-heading">
      <div>
        <h1>选做测验</h1>
        <p class="muted">答案与视频学习状态分开记录；不设置倒计时或必过分数。</p>
      </div>
      <el-button @click="backToCenter">返回测验中心</el-button>
    </div>

    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert v-if="errorMessage" type="error" :closable="false" show-icon title="操作未完成" :description="errorMessage" />
    <el-alert
      v-if="versionConflict"
      type="warning"
      :closable="false"
      show-icon
      title="版本冲突"
      description="当前答案草稿已保留。重新加载会获取最新版本，不会自动交卷或覆盖本地未保存答案。"
    >
      <el-button v-if="courseId" type="warning" plain :loading="reloading" @click="reloadLatestAttempt">重新加载最新作答</el-button>
    </el-alert>
    <el-skeleton v-if="loading" :rows="8" animated />

    <el-card v-else-if="description && !attempt && !result" class="description-card">
      <template #header>
        <div class="title-row">
          <h2>{{ description.title }}</h2>
          <el-tag type="info">选做</el-tag>
        </div>
      </template>
      <p class="description">{{ description.description || '本测验用于检验学习成果。' }}</p>
      <dl class="quiz-facts">
        <div><dt>题目数量</dt><dd>{{ description.questionCount }}</dd></div>
        <div><dt>总分</dt><dd>{{ description.totalScore }}</dd></div>
        <div><dt>重复作答</dt><dd>{{ description.allowRetake ? '允许' : '不允许' }}</dd></div>
      </dl>
      <h3>题型说明</h3>
      <ul class="type-guides">
        <li v-for="guide in description.questionTypes" :key="guide.type">
          <strong>{{ typeLabels[guide.type] }}：</strong>{{ guide.instruction }}
        </li>
      </ul>
      <p v-if="description.latestAttempt" class="notice">
        最近成绩：{{ description.latestAttempt.score }} / {{ description.latestAttempt.totalScore }} 分；
        交卷于 {{ formatDateTime(description.latestAttempt.submittedAt) }}。
      </p>
      <p class="notice">同一课程已有未交卷记录时会优先恢复，不会重复创建。每次主动重考使用新的内存幂等键。</p>
      <el-button type="primary" :loading="starting" :disabled="!courseId" @click="startAttempt">
        {{ description.latestAttempt ? '重新作答' : '开始或恢复作答' }}
      </el-button>
    </el-card>

    <el-card v-else-if="resumeAvailable && !attempt && !result" class="description-card">
      <template #header>恢复未交卷作答</template>
      <p>服务端保留了本课程的未交卷记录。恢复后会加载已保存答案和最新版本。</p>
      <el-button type="primary" :loading="starting" @click="startAttempt">恢复作答</el-button>
    </el-card>

    <form v-else-if="attempt && attempt.status !== 'SUBMITTED'" class="answer-form" @submit.prevent="persistAnswers()">
      <el-card>
        <template #header>
          <div class="title-row">
            <h2>{{ attempt.quiz.title }}</h2>
            <span class="muted">已答 {{ answeredCount }} / {{ questions.length }} 题</span>
          </div>
        </template>
        <p class="description">{{ attempt.quiz.description || '本测验用于检验学习成果。' }}</p>
        <p class="muted">总分 {{ attempt.quiz.totalScore }} 分 · 开始于 {{ formatDateTime(attempt.startedAt) }}</p>
        <p class="notice" role="status" aria-live="polite">答案修改后会自动保存，也可手动保存。交卷前会保存完整答案快照。</p>
        <el-alert v-if="saveError" type="error" :closable="false" show-icon title="答案保存失败" :description="saveError" />
      </el-card>

      <fieldset v-for="(question, index) in questions" :key="question.id" class="question-card">
        <legend>
          <span class="question-number">{{ index + 1 }}.</span>
          {{ question.stem }}
          <span class="muted">（{{ typeLabels[question.type] }}，{{ question.score }} 分）</span>
        </legend>
        <div class="options">
          <label
            v-for="option in question.options"
            :key="option.id"
            class="option"
            :class="{ selected: (answers[question.id] ?? []).includes(option.id) }"
          >
            <input
              v-if="question.type === 'MULTIPLE_CHOICE'"
              type="checkbox"
              :name="`question-${question.id}`"
              :value="option.id"
              :checked="(answers[question.id] ?? []).includes(option.id)"
              :disabled="submitting"
              @change="selectOption(question, option.id)"
            />
            <input
              v-else
              type="radio"
              :name="`question-${question.id}`"
              :value="option.id"
              :checked="(answers[question.id] ?? []).includes(option.id)"
              :disabled="submitting"
              @change="selectOption(question, option.id)"
            />
            <span>{{ option.text }}</span>
          </label>
        </div>
      </fieldset>

      <div class="actions">
        <el-button native-type="submit" :loading="saving" :disabled="submitting || versionConflict || !dirty">保存答案</el-button>
        <el-button type="primary" :loading="submitting" :disabled="saving || starting || versionConflict" @click="requestSubmit">
          交卷
        </el-button>
        <span class="muted">{{ dirty ? '有未保存修改' : '答案已保存' }}</span>
      </div>
    </form>

    <QuizResultView
      v-else-if="result"
      :result="result"
      :course-id="courseId"
      @retake="retake"
      @back-to-course="backToCourse"
      @back-to-center="backToCenter"
    />

    <div v-if="submitConfirmOpen" class="dialog-backdrop" @keydown.esc="submitConfirmOpen = false">
      <section ref="submitDialog" class="confirm-dialog" role="alertdialog" aria-modal="true" aria-labelledby="submit-title" aria-describedby="submit-description">
        <h2 id="submit-title">确认交卷</h2>
        <p id="submit-description">还有 {{ unansweredCount }} 道题未作答，未答题将计 0 分。交卷后答案锁定，确认继续？</p>
        <div class="dialog-actions">
          <el-button :disabled="submitting" @click="submitConfirmOpen = false">继续答题</el-button>
          <el-button type="primary" :loading="submitting" @click="confirmSubmit">确认交卷</el-button>
        </div>
      </section>
    </div>
  </main>
</template>

<style scoped>
.page-stack { display: grid; gap: 18px; max-width: 1080px; margin: 0 auto; padding: 24px 18px; }
.page-heading, .title-row, .actions, .dialog-actions { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }
.page-heading h1, .title-row h2 { margin: 0; }
.muted, .status { margin: 0; color: #6b7280; font-size: 13px; }
.description-card { display: grid; gap: 14px; }
.description-card :deep(.el-card__header) { width: auto; }
.description { margin: 0; white-space: pre-wrap; }
.quiz-facts { display: flex; flex-wrap: wrap; gap: 24px; margin: 0; }
.quiz-facts div { display: grid; gap: 4px; }
.quiz-facts dt { color: #6b7280; font-size: 13px; }
.quiz-facts dd { margin: 0; font-size: 18px; font-weight: 600; }
.type-guides { margin: 0; padding-left: 22px; }
.notice { margin: 0; padding: 12px 14px; border-radius: 8px; background: #f9fafb; color: #4b5563; font-size: 13px; }
.answer-form { display: grid; gap: 16px; }
.question-card { min-width: 0; margin: 0; padding: 18px; border: 1px solid #e5e7eb; border-radius: 10px; background: #fff; }
.question-card legend { max-width: 100%; padding: 0 8px; font-size: 16px; font-weight: 600; white-space: pre-wrap; }
.question-number { color: #1d4ed8; }
.options { display: grid; gap: 10px; margin-top: 14px; }
.option { display: flex; align-items: flex-start; gap: 10px; padding: 12px; border: 1px solid #d1d5db; border-radius: 8px; cursor: pointer; }
.option.selected { border-color: #60a5fa; background: #eff6ff; }
.option input { margin-top: 3px; }
.option span { white-space: pre-wrap; }
.actions { justify-content: flex-start; }
.dialog-backdrop { position: fixed; inset: 0; z-index: 2000; display: grid; place-items: center; padding: 20px; background: rgb(0 0 0 / 35%); }
.confirm-dialog { width: min(520px, 100%); padding: 22px; border-radius: 10px; background: #fff; }
.confirm-dialog h2 { margin-top: 0; }
.dialog-actions { justify-content: flex-end; margin-top: 18px; }
</style>
