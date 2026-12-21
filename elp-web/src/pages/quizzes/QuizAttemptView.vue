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
const retakeError = ref('')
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
  retakeError.value = ''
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
  retakeError.value = ''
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
  const currentResult = result.value
  const requestedCourseId = courseId.value
  if (starting.value || !currentResult || !requestedCourseId) return
  const operationToken = loadToken
  if (!createKey.value) createKey.value = newQuizIdempotencyKey()
  starting.value = true
  errorMessage.value = ''
  retakeError.value = ''
  statusText.value = '正在开始新的作答……'
  try {
    const data = await startOrResumeQuizAttempt(requestedCourseId, createKey.value)
    if (operationToken !== loadToken) return
    const submittedResult = data.status === 'SUBMITTED'
      ? await getQuizAttemptResult(data.attemptId)
      : null
    if (operationToken !== loadToken) return
    resetAttemptState()
    if (submittedResult) await showResult(submittedResult)
    else applyAttempt(data)
  } catch (error) {
    if (operationToken !== loadToken) return
    const display = describeQuizError(error)
    retakeError.value = display.message
    statusText.value = '重新作答失败，原测验结果已保留，请重试。'
    if (display.code === 'IDEMPOTENCY_CONFLICT') createKey.value = ''
    return
  } finally {
    if (operationToken === loadToken) starting.value = false
  }
  if (!isNewAttempt.value) {
    skipNextRouteLoad = true
    await router.replace({ path: '/quizzes/attempts/new', query: { courseId: requestedCourseId } })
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

function goToQuestion(index: number): void {
  const target = document.getElementById(`quiz-question-${index + 1}`)
  if (!target) return
  target.scrollIntoView?.({ behavior: 'smooth', block: 'start' })
  target.querySelector<HTMLInputElement>('input:not(:disabled)')?.focus({ preventScroll: true })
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
    <header class="page-heading">
      <div class="page-heading-copy">
        <h1>选做测验</h1>
        <p class="muted">答案与视频学习状态分开记录；不设置倒计时或必过分数。</p>
      </div>
      <div class="page-actions">
        <el-button @click="backToCenter">返回测验中心</el-button>
      </div>
    </header>

    <p class="page-status status" role="status" aria-live="polite">{{ statusText }}</p>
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
    <div v-if="loading" class="attempt-skeleton surface-panel" aria-hidden="true">
      <el-skeleton :rows="8" animated />
    </div>

    <el-card v-else-if="description && !attempt && !result" class="description-card" shadow="never">
      <template #header>
        <div class="title-row">
          <div class="description-title">
            <span class="description-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24">
                <path d="M9 4h6M8 6H6.5A1.5 1.5 0 0 0 5 7.5v12A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5v-12A1.5 1.5 0 0 0 17.5 6H16M9 3h6v4H9V3Z" />
                <path d="m8.5 13 2 2 4.5-4.5" />
              </svg>
            </span>
            <div>
              <span class="card-eyebrow">课程选做测验</span>
              <h2>{{ description.title }}</h2>
            </div>
          </div>
          <span class="ui-badge new">选做</span>
        </div>
      </template>
      <p class="description">{{ description.description || '本测验用于检验学习成果。' }}</p>
      <dl class="quiz-facts">
        <div><dt>题目数量</dt><dd>{{ description.questionCount }}<small>题</small></dd></div>
        <div><dt>总分</dt><dd>{{ description.totalScore }}<small>分</small></dd></div>
        <div><dt>重复作答</dt><dd>{{ description.allowRetake ? '允许' : '不允许' }}</dd></div>
      </dl>
      <div class="type-guide-panel">
        <h3>题型说明</h3>
        <ul class="type-guides">
          <li v-for="guide in description.questionTypes" :key="guide.type">
            <strong>{{ typeLabels[guide.type] }}：</strong>{{ guide.instruction }}
          </li>
        </ul>
      </div>
      <p v-if="description.latestAttempt" class="notice">
        最近成绩：{{ description.latestAttempt.score }} / {{ description.latestAttempt.totalScore }} 分；
        交卷于 {{ formatDateTime(description.latestAttempt.submittedAt) }}。
      </p>
      <p class="notice">同一课程已有未交卷记录时会优先恢复，不会重复创建。每次主动重考使用新的内存幂等键。</p>
      <div class="description-actions">
        <el-button type="primary" :loading="starting" :disabled="!courseId" @click="startAttempt">
          {{ description.latestAttempt ? '重新作答' : '开始或恢复作答' }}
        </el-button>
        <span>答案会自动保存，交卷前仍可检查。</span>
      </div>
    </el-card>

    <el-card v-else-if="resumeAvailable && !attempt && !result" class="description-card resume-card" shadow="never">
      <template #header>
        <h2>恢复未交卷作答</h2>
      </template>
      <p>服务端保留了本课程的未交卷记录。恢复后会加载已保存答案和最新版本。</p>
      <div class="description-actions">
        <el-button type="primary" :loading="starting" @click="startAttempt">恢复作答</el-button>
      </div>
    </el-card>

    <form v-else-if="attempt && attempt.status !== 'SUBMITTED'" class="answer-form" @submit.prevent="persistAnswers()">
      <section class="attempt-overview surface-panel" aria-labelledby="attempt-quiz-title">
        <div class="panel-heading">
          <div>
            <span class="card-eyebrow">作答中</span>
            <h2 id="attempt-quiz-title">{{ attempt.quiz.title }}</h2>
            <p>{{ attempt.quiz.description || '本测验用于检验学习成果。' }}</p>
          </div>
          <span class="ui-badge new">已答 {{ answeredCount }} / {{ questions.length }} 题</span>
        </div>
        <div class="attempt-meta">
          <span>总分 {{ attempt.quiz.totalScore }} 分</span>
          <span>开始于 {{ formatDateTime(attempt.startedAt) }}</span>
        </div>
        <p class="notice" role="status" aria-live="polite">答案修改后会自动保存，也可手动保存。交卷前会保存完整答案快照。</p>
        <el-alert v-if="saveError" type="error" :closable="false" show-icon title="答案保存失败" :description="saveError" />
      </section>

      <div class="attempt-workspace">
        <div class="question-list">
          <fieldset
            v-for="(question, index) in questions"
            :id="`quiz-question-${index + 1}`"
            :key="question.id"
            class="question-card surface-panel"
          >
            <legend class="sr-only">第 {{ index + 1 }} 题：{{ question.stem }}</legend>
            <div class="question-heading">
              <span class="question-number" aria-hidden="true">{{ String(index + 1).padStart(2, '0') }}</span>
              <div class="question-copy">
                <h3>{{ question.stem }}</h3>
                <p>{{ typeLabels[question.type] }} · {{ question.score }} 分</p>
              </div>
            </div>
            <div class="options">
              <label
                v-for="(option, optionIndex) in question.options"
                :key="option.id"
                class="option"
                :class="{ selected: (answers[question.id] ?? []).includes(option.id) }"
              >
                <span class="option-letter" aria-hidden="true">{{ String.fromCharCode(65 + optionIndex) }}</span>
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
                <span class="option-text">{{ option.text }}</span>
              </label>
            </div>
          </fieldset>
        </div>

        <aside class="attempt-sidebar surface-panel" aria-labelledby="attempt-progress-title">
          <div class="sidebar-heading">
            <div>
              <span class="card-eyebrow">题目导航</span>
              <h2 id="attempt-progress-title">答题进度</h2>
            </div>
            <strong>{{ answeredCount }} / {{ questions.length }}</strong>
          </div>
          <progress class="progress-bar" :value="answeredCount" :max="questions.length" aria-label="已作答题目进度">
            {{ answeredCount }} / {{ questions.length }}
          </progress>
          <p class="sidebar-summary">
            {{ unansweredCount > 0 ? `还有 ${unansweredCount} 道题未作答` : '已完成全部题目，可保存后交卷。' }}
          </p>
          <nav class="question-nav" aria-label="题号导航">
            <button
              v-for="(question, index) in questions"
              :key="question.id"
              type="button"
              class="question-nav-button"
              :class="{ answered: (answers[question.id] ?? []).length > 0 }"
              :aria-label="`第 ${index + 1} 题，${(answers[question.id] ?? []).length > 0 ? '已作答' : '未作答'}`"
              @click="goToQuestion(index)"
            >
              {{ index + 1 }}
              <span class="nav-dot" aria-hidden="true"></span>
            </button>
          </nav>
          <div class="sidebar-legend" aria-hidden="true">
            <span><i class="legend-dot answered"></i>已作答</span>
            <span><i class="legend-dot"></i>未作答</span>
          </div>
          <p class="sidebar-tip">点击题号可快速定位题目，选中状态会随答案同步更新。</p>
        </aside>

        <div class="answer-actions actions surface-panel">
          <div class="action-status" :class="{ 'is-dirty': dirty && !saving, 'is-saving': saving }">
            <span class="status-dot" aria-hidden="true"></span>
            <span>{{ saving ? '正在保存答案…' : dirty ? '有未保存修改' : '答案已保存' }}</span>
          </div>
          <div class="action-buttons">
            <el-button native-type="submit" :loading="saving" :disabled="submitting || versionConflict || !dirty">保存答案</el-button>
            <el-button type="primary" :loading="submitting" :disabled="saving || starting || versionConflict" @click="requestSubmit">
              交卷
            </el-button>
          </div>
        </div>
      </div>
    </form>

    <div v-else-if="result" class="result-shell">
      <el-alert
        v-if="retakeError"
        class="retake-error"
        type="error"
        :closable="false"
        show-icon
        title="重新作答未完成"
        :description="retakeError"
      >
        <el-button type="primary" plain :loading="starting" @click="retake">重试重新作答</el-button>
      </el-alert>
      <QuizResultView
        :result="result"
        :course-id="courseId"
        @retake="retake"
        @back-to-course="backToCourse"
        @back-to-center="backToCenter"
      />
    </div>

    <div v-if="submitConfirmOpen" class="dialog-backdrop" @keydown.esc="submitConfirmOpen = false">
      <section ref="submitDialog" class="confirm-dialog surface-panel" role="alertdialog" aria-modal="true" aria-labelledby="submit-title" aria-describedby="submit-description">
        <span class="dialog-icon" aria-hidden="true">
          <svg viewBox="0 0 24 24">
            <path d="M12 8v5M12 17h.01" />
            <path d="M10.3 4.1 2.8 17a2 2 0 0 0 1.7 3h15a2 2 0 0 0 1.7-3L13.7 4.1a2 2 0 0 0-3.4 0Z" />
          </svg>
        </span>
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
.attempt-page {
  min-width: 0;
}

.card-eyebrow {
  display: block;
  color: var(--elp-muted);
  font-size: 11px;
  font-weight: 400;
  letter-spacing: 0.5px;
}

.page-eyebrow {
  margin-bottom: 7px;
  letter-spacing: 0.16em;
}

.page-status {
  min-height: 20px;
  margin: 0;
  color: var(--elp-muted);
  font-size: 13px;
}

.attempt-skeleton {
  padding: 26px;
}

.description-card {
  overflow: hidden;
}

.description-card :deep(.el-card__header) {
  padding: 14px 20px;
  border-bottom: 1px solid var(--elp-hairline);
  background: var(--elp-surface);
}

.description-card :deep(.el-card__body) {
  display: grid;
  gap: 16px;
}

.description-card h2,
.resume-card h2 {
  margin: 0;
  color: var(--elp-text);
  font-size: 16px;
  font-weight: 600;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.title-row,
.description-title,
.description-actions,
.question-heading,
.sidebar-heading,
.action-status,
.dialog-actions {
  display: flex;
  align-items: center;
}

.title-row,
.description-actions,
.sidebar-heading,
.dialog-actions {
  justify-content: space-between;
  gap: 14px;
}

.title-row {
  align-items: flex-start;
}

.description-title {
  align-items: flex-start;
  gap: 13px;
  min-width: 0;
}

.description-icon {
  display: grid;
  width: 44px;
  height: 44px;
  flex: 0 0 auto;
  place-items: center;
  border: 1px solid #dbeafe;
  border-radius: 13px;
  background: var(--elp-surface);
  color: var(--elp-primary-dark);
}

.description-icon svg,
.dialog-icon svg {
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.7;
}

.description-icon svg {
  width: 23px;
  height: 23px;
}

.description-title h2 {
  margin-top: 4px;
}

.description {
  margin: 0;
  color: var(--elp-text);
  font-size: 14px;
  line-height: 1.8;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.quiz-facts {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin: 0;
  padding: 12px 14px;
  border: 1px solid var(--elp-hairline);
  border-radius: var(--elp-radius-md);
  background: var(--elp-surface-soft);
}

.quiz-facts > div {
  padding: 0;
}

.quiz-facts dt {
  color: var(--elp-muted);
  font-size: 12px;
}

.quiz-facts dd {
  margin: 7px 0 0;
  color: var(--elp-navy);
  font-size: 20px;
  font-weight: 700;
}

.quiz-facts small {
  margin-left: 4px;
  color: var(--elp-muted);
  font-size: 12px;
  font-weight: 500;
}

.type-guide-panel {
  padding: 12px 14px;
  border: 1px solid var(--elp-border);
  border-radius: var(--elp-radius-md);
  background: var(--elp-surface);
}

.type-guide-panel h3 {
  margin: 0;
  color: var(--elp-text);
  font-size: 14px;
}

.type-guides {
  display: grid;
  gap: 7px;
  margin: 11px 0 0;
  padding-left: 20px;
  color: var(--elp-muted);
  font-size: 13px;
  line-height: 1.7;
}

.type-guides strong {
  color: var(--elp-text);
}

.notice {
  margin: 0;
  padding: 10px 14px;
  border: 1px solid var(--elp-border);
  border-radius: var(--elp-radius-md);
  background: var(--elp-surface-soft);
  color: var(--elp-text-secondary);
  font-size: 13px;
  line-height: 1.7;
}

.description-actions {
  flex-wrap: wrap;
  justify-content: flex-start;
  padding-top: 2px;
}

.description-actions > span {
  color: var(--elp-muted);
  font-size: 12px;
}

.resume-card > p {
  margin: 0;
  color: var(--elp-muted);
  line-height: 1.7;
}

.answer-form {
  display: grid;
  min-width: 0;
  gap: 18px;
}

.attempt-overview {
  padding: 22px;
}

.attempt-overview .panel-heading {
  align-items: flex-start;
}

.attempt-overview .panel-heading p {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.attempt-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 20px;
  margin-bottom: 14px;
  color: var(--elp-muted);
  font-size: 12px;
}

.attempt-workspace {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 320px;
  grid-template-areas:
    "questions progress"
    "actions progress";
  align-items: start;
  gap: 18px;
  min-width: 0;
}

.question-list {
  display: grid;
  grid-area: questions;
  gap: 16px;
  min-width: 0;
}

.question-card {
  min-width: 0;
  margin: 0;
  padding: 18px 20px;
  scroll-margin-top: 92px;
}

.question-heading {
  align-items: flex-start;
  gap: 12px;
}

.question-number {
  display: grid;
  width: 30px;
  height: 30px;
  flex: 0 0 auto;
  place-items: center;
  border-radius: var(--elp-radius-md);
  background: var(--elp-primary-soft);
  color: var(--elp-primary);
  font-size: 13px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.question-copy {
  min-width: 0;
}

.question-copy h3 {
  margin: 1px 0 0;
  color: var(--elp-text);
  font-size: 14px;
  font-weight: 500;
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.question-copy p {
  margin: 5px 0 0;
  color: var(--elp-muted);
  font-size: 12px;
}

.options {
  display: grid;
  gap: 8px;
  margin-top: 14px;
}

.option {
  display: flex;
  min-width: 0;
  align-items: flex-start;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--elp-border);
  border-radius: var(--elp-radius-md);
  background: var(--elp-surface);
  cursor: pointer;
  transition: border-color 0.16s ease, background-color 0.16s ease, box-shadow 0.16s ease;
}

.option:hover {
  border-color: #bfdbfe;
  background: #f8fbff;
}

.option:focus-within {
  border-color: var(--elp-primary);
  box-shadow: 0 0 0 3px rgb(37 99 235 / 12%);
}

.option.selected {
  border-color: var(--elp-primary);
  background: var(--elp-primary-soft);
}

.option-letter {
  display: grid;
  width: 22px;
  height: 22px;
  flex: 0 0 auto;
  place-items: center;
  border: 1px solid var(--elp-border-control);
  border-radius: 6px;
  background: var(--elp-surface-soft);
  color: var(--elp-muted);
  font-size: 12px;
  font-weight: 500;
}

.option.selected .option-letter {
  border-color: #bfdbfe;
  background: var(--elp-surface);
  color: var(--elp-primary-dark);
}

.option input {
  width: 16px;
  height: 16px;
  flex: 0 0 auto;
  margin: 5px 0 0;
  accent-color: var(--elp-primary);
  cursor: pointer;
}

.option-text {
  min-width: 0;
  padding-top: 2px;
  color: var(--elp-text);
  font-size: 14px;
  line-height: 1.65;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.attempt-sidebar {
  position: sticky;
  top: 92px;
  grid-area: progress;
  align-self: start;
  padding: 16px 20px;
}

.sidebar-heading {
  align-items: flex-start;
}

.sidebar-heading h2 {
  margin: 4px 0 0;
  color: var(--elp-text);
  font-size: 15px;
  font-weight: 600;
}

.sidebar-heading > strong {
  color: var(--elp-primary-dark);
  font-size: 14px;
  white-space: nowrap;
}

.progress-bar {
  display: block;
  width: 100%;
  height: 8px;
  margin-top: 16px;
  overflow: hidden;
  border: 0;
  border-radius: 999px;
  background: var(--elp-border);
  appearance: none;
}

.progress-bar::-webkit-progress-bar {
  border-radius: 999px;
  background: var(--elp-border);
}

.progress-bar::-webkit-progress-value {
  border-radius: 999px;
  background: linear-gradient(90deg, var(--elp-primary), var(--elp-primary-dark));
  transition: width 0.2s ease;
}

.progress-bar::-moz-progress-bar {
  border-radius: 999px;
  background: var(--elp-primary);
}

.sidebar-summary {
  margin: 9px 0 0;
  color: var(--elp-muted);
  font-size: 12px;
  line-height: 1.6;
}

.question-nav {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
  margin-top: 15px;
}

.question-nav-button {
  position: relative;
  display: grid;
  height: 36px;
  place-items: center;
  border: 1px solid var(--elp-border-control);
  border-radius: var(--elp-radius-sm);
  background: var(--elp-surface-soft);
  color: var(--elp-muted);
  font-size: 13px;
  font-weight: 650;
  cursor: pointer;
  transition: border-color 0.16s ease, background-color 0.16s ease, color 0.16s ease;
}

.question-nav-button:hover {
  border-color: #bfdbfe;
  color: var(--elp-primary-dark);
}

.question-nav-button.answered {
  border-color: #bfdbfe;
  background: var(--elp-primary-soft);
  color: var(--elp-primary-dark);
}

.nav-dot {
  position: absolute;
  right: 5px;
  bottom: 5px;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #cbd5e1;
}

.question-nav-button.answered .nav-dot {
  background: var(--elp-primary);
}

.sidebar-legend {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 14px;
  margin-top: 13px;
  color: var(--elp-muted);
  font-size: 11px;
}

.sidebar-legend span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.legend-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #cbd5e1;
}

.legend-dot.answered {
  background: var(--elp-primary);
}

.sidebar-tip {
  margin: 14px 0 0;
  padding-top: 13px;
  border-top: 1px solid var(--elp-border);
  color: var(--elp-muted);
  font-size: 11px;
  line-height: 1.65;
}

.answer-actions {
  position: sticky;
  bottom: 16px;
  z-index: 5;
  display: flex;
  grid-area: actions;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 14px 20px;
}

.action-status {
  gap: 7px;
  color: var(--elp-muted);
  font-size: 12px;
}

.status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--elp-success);
}

.action-status.is-dirty .status-dot {
  background: var(--elp-warning);
}

.action-status.is-saving .status-dot {
  background: var(--elp-primary);
}

.action-buttons {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 10px;
}

.result-shell {
  min-width: 0;
}

.result-shell :deep(.result-view) {
  gap: 20px;
}

.result-shell :deep(.retake-error) {
  margin-bottom: 16px;
}

.result-shell :deep(.muted) {
  color: var(--elp-muted);
}

.result-shell :deep(.result-heading) {
  position: relative;
  overflow: hidden;
  padding: 28px 30px;
  border: 1px solid rgb(147 197 253 / 22%);
  border-radius: var(--elp-radius);
  background:
    radial-gradient(circle at 88% 18%, rgb(96 165 250 / 32%), transparent 34%),
    linear-gradient(125deg, var(--elp-navy), #17356f);
  box-shadow: 0 16px 36px rgb(16 29 63 / 18%);
}

.result-shell :deep(.result-heading h2) {
  color: #fff;
  font-size: 25px;
}

.result-shell :deep(.result-heading .muted) {
  margin-top: 8px;
  color: #bfdbfe;
}

.result-shell :deep(.score) {
  display: flex;
  align-items: baseline;
  gap: 5px;
  padding: 14px 20px;
  border: 1px solid rgb(255 255 255 / 24%);
  border-radius: 14px;
  background: rgb(255 255 255 / 12%);
  color: #eff6ff;
  box-shadow: inset 0 1px 0 rgb(255 255 255 / 12%);
}

.result-shell :deep(.score strong) {
  color: #fff;
  font-size: 44px;
  line-height: 1;
}

.result-shell :deep(.score span) {
  font-size: 14px;
}

.result-shell :deep(.notice) {
  margin: 0;
  padding: 13px 15px;
  border: 1px solid #dbeafe;
  border-radius: 11px;
  background: var(--elp-primary-soft);
  color: #475569;
  line-height: 1.7;
}

.result-shell :deep(.question-results) {
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.result-shell :deep(.question-result) {
  min-width: 0;
  padding: 20px;
  border-color: var(--elp-border);
  border-radius: var(--elp-radius);
  box-shadow: var(--elp-shadow-soft);
}

.result-shell :deep(.question-heading) {
  align-items: flex-start;
}

.result-shell :deep(.question-heading h3) {
  color: var(--elp-text);
  font-size: 15px;
  line-height: 1.65;
  overflow-wrap: anywhere;
}

.result-shell :deep(.question-score) {
  flex: 0 0 auto;
  padding: 5px 9px;
  border-radius: 999px;
  background: var(--elp-primary-soft);
  color: var(--elp-primary-dark);
  font-size: 12px;
}

.result-shell :deep(.selected-answer) {
  margin-top: 15px;
  padding: 13px 14px;
  border: 1px solid var(--elp-border);
  border-radius: 10px;
  background: var(--elp-surface-soft);
}

.result-shell :deep(.selected-answer ul) {
  margin-top: 8px;
  padding-left: 20px;
  color: var(--elp-text);
  line-height: 1.7;
  overflow-wrap: anywhere;
}

.result-shell :deep(.answer-label) {
  color: var(--elp-text);
  font-size: 12px;
}

.result-shell :deep(.actions) {
  justify-content: flex-end;
  padding-top: 2px;
}

.dialog-backdrop {
  position: fixed;
  inset: 0;
  z-index: 2000;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgb(15 23 42 / 48%);
  backdrop-filter: blur(3px);
}

.confirm-dialog {
  width: min(500px, 100%);
  padding: 24px;
  box-shadow: 0 24px 64px rgb(15 23 42 / 24%);
}

.dialog-icon {
  display: grid;
  width: 44px;
  height: 44px;
  place-items: center;
  border-radius: 13px;
  background: #fff7ed;
  color: var(--elp-warning);
}

.dialog-icon svg {
  width: 23px;
  height: 23px;
}

.confirm-dialog h2 {
  margin: 15px 0 0;
  color: var(--elp-navy);
  font-size: 21px;
}

.confirm-dialog p {
  margin: 10px 0 0;
  color: var(--elp-muted);
  font-size: 14px;
  line-height: 1.75;
}

.dialog-actions {
  flex-wrap: wrap;
  justify-content: flex-end;
  margin-top: 22px;
}

@media (max-width: 980px) {
  .attempt-workspace {
    grid-template-columns: minmax(0, 1fr);
    grid-template-areas:
      "progress"
      "questions"
      "actions";
  }

  .attempt-sidebar {
    position: static;
  }

  .question-nav {
    grid-template-columns: repeat(auto-fit, minmax(44px, 1fr));
  }

  .result-shell :deep(.question-results) {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 680px) {
  .page-heading {
    align-items: flex-start;
    flex-direction: column;
  }

  .page-actions {
    width: 100%;
  }

  .description-card :deep(.el-card__header),
  .description-card :deep(.el-card__body) {
    padding: 16px;
  }

  .quiz-facts {
    grid-template-columns: 1fr;
  }

  .attempt-overview {
    padding: 16px;
  }

  .attempt-overview .panel-heading {
    flex-direction: column;
  }

  .question-card {
    padding: 16px;
  }

  .answer-actions {
    position: static;
    align-items: stretch;
    flex-direction: column;
  }

  .action-buttons {
    width: 100%;
  }

  .action-buttons .el-button {
    flex: 1 1 auto;
  }

  .result-shell :deep(.result-heading) {
    padding: 22px;
  }

  .result-shell :deep(.score) {
    padding: 12px 15px;
  }

  .result-shell :deep(.score strong) {
    font-size: 36px;
  }

  .result-shell :deep(.actions .el-button) {
    flex: 1 1 auto;
  }
}

@media (max-width: 440px) {
  .option {
    gap: 8px;
    padding: 11px;
  }

  .option-letter {
    width: 23px;
    height: 23px;
  }

  .option input {
    margin-top: 4px;
  }

  .result-shell :deep(.result-heading) {
    align-items: flex-start;
    flex-direction: column;
  }

  .result-shell :deep(.score) {
    width: 100%;
    justify-content: center;
  }

  .dialog-actions .el-button {
    flex: 1 1 auto;
  }
}

@media (prefers-reduced-motion: reduce) {
  .option,
  .question-nav-button,
  .progress-bar::-webkit-progress-value {
    animation: none;
    transition: none;
  }
}
</style>
