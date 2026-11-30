<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'

import { ApiError } from '@/api/client'
import type { CourseDetailData } from '@/api/management/types'
import {
  createManagementQuizQuestion,
  deleteManagementQuizQuestion,
  describeQuizError,
  getManagementQuiz,
  updateManagementQuizQuestion,
  upsertManagementQuiz,
  type ManagementQuizData,
  type ManagementQuizQuestion,
  type QuizQuestionInput,
  type QuizQuestionType,
} from '@/api/quizzes'
import QuizQuestionEditor from '@/components/quiz/QuizQuestionEditor.vue'

const props = defineProps<{
  course: CourseDetailData
}>()

const quiz = ref<ManagementQuizData | null>(null)
const loading = ref(false)
const busy = ref(false)
const errorMessage = ref('')
const configConflict = ref(false)
const activeProtection = ref(false)
const statusText = ref('正在加载测验配置……')
const form = reactive({ enabled: false, title: '', description: '', version: 0 })
const editorOpen = ref(false)
const editingQuestion = ref<ManagementQuizQuestion | null>(null)
const editorError = ref('')
const deleteTarget = ref<ManagementQuizQuestion | null>(null)
const deleteDialog = ref<HTMLElement | null>(null)

const typeLabels: Record<QuizQuestionType, string> = {
  SINGLE_CHOICE: '单选题',
  MULTIPLE_CHOICE: '多选题',
  TRUE_FALSE: '判断题',
}
const sortedQuestions = computed(() => [...(quiz.value?.questions ?? [])].sort((a, b) => a.sortOrder - b.sortOrder))
const nextSortOrder = computed(() => Math.max(0, ...sortedQuestions.value.map((question) => question.sortOrder)) + 1)

function emptyQuiz(): ManagementQuizData {
  return {
    id: '',
    courseId: props.course.id,
    enabled: false,
    title: `${props.course.title}测验`,
    description: null,
    version: 0,
    questionCount: 0,
    totalScore: 0,
    questions: [],
  }
}

function applyQuiz(data: ManagementQuizData): void {
  quiz.value = data
  form.enabled = data.enabled
  form.title = data.title
  form.description = data.description ?? ''
  form.version = data.version
}

async function loadQuiz(): Promise<boolean> {
  if (!props.course.capabilities.canManageQuiz) return false
  loading.value = true
  errorMessage.value = ''
  configConflict.value = false
  activeProtection.value = false
  statusText.value = '正在加载测验配置……'
  try {
    applyQuiz(await getManagementQuiz(props.course.id))
    statusText.value = '测验配置已加载。'
    return true
  } catch (error) {
    if (error instanceof ApiError && error.code === 'NOT_FOUND') {
      applyQuiz(emptyQuiz())
      statusText.value = '尚未配置测验；保存后将创建独立测验配置。'
      return true
    }
    errorMessage.value = describeQuizError(error).message
    statusText.value = '测验配置加载失败，请重试。'
    return false
  } finally {
    loading.value = false
  }
}

async function saveConfig(): Promise<void> {
  if (busy.value || loading.value) return
  if (!form.title.trim()) {
    errorMessage.value = '请填写测验名称。'
    return
  }
  if (form.title.trim().length > 200) {
    errorMessage.value = '测验名称不能超过 200 个字符。'
    return
  }
  if (form.description.length > 5000) {
    errorMessage.value = '测验说明不能超过 5000 个字符。'
    return
  }
  busy.value = true
  errorMessage.value = ''
  configConflict.value = false
  statusText.value = '正在保存测验配置……'
  try {
    applyQuiz(await upsertManagementQuiz(props.course.id, {
      enabled: form.enabled,
      title: form.title.trim(),
      description: form.description.trim() || null,
      version: form.version,
    }))
    statusText.value = '测验配置已保存。'
  } catch (error) {
    const display = describeQuizError(error)
    errorMessage.value = display.message
    configConflict.value = display.code === 'VERSION_CONFLICT'
    statusText.value = '测验配置保存失败，请根据提示重试。'
  } finally {
    busy.value = false
  }
}

function openNewQuestion(): void {
  if (!quiz.value?.id || busy.value) {
    if (!quiz.value?.id) errorMessage.value = '请先保存测验配置，再新增题目。'
    return
  }
  editingQuestion.value = null
  editorError.value = ''
  editorOpen.value = true
}

function openEditQuestion(question: ManagementQuizQuestion): void {
  if (busy.value) return
  editingQuestion.value = question
  editorError.value = ''
  editorOpen.value = true
}

function cancelEditor(): void {
  editorOpen.value = false
  editingQuestion.value = null
  editorError.value = ''
}

async function saveQuestion(payload: QuizQuestionInput & { version?: number }): Promise<void> {
  if (busy.value || !quiz.value?.id) return
  busy.value = true
  editorError.value = ''
  try {
    if (editingQuestion.value) {
      await updateManagementQuizQuestion(props.course.id, editingQuestion.value.id, {
        ...payload,
        version: editingQuestion.value.version,
      })
    } else {
      await createManagementQuizQuestion(props.course.id, payload)
    }
    editorOpen.value = false
    editingQuestion.value = null
    const loaded = await loadQuiz()
    statusText.value = loaded ? '题目已保存，测验版本已刷新。' : '题目已保存，但配置刷新失败，请重试。'
  } catch (error) {
    const display = describeQuizError(error)
    editorError.value = display.message
    activeProtection.value = display.code === 'QUIZ_HAS_ACTIVE_ATTEMPTS'
    statusText.value = '题目保存失败，当前编辑草稿已保留。'
  } finally {
    busy.value = false
  }
}

function askDelete(question: ManagementQuizQuestion): void {
  if (busy.value) return
  deleteTarget.value = question
  void nextTick(() => deleteDialog.value?.querySelector<HTMLButtonElement>('button')?.focus())
}

async function confirmDelete(): Promise<void> {
  const target = deleteTarget.value
  if (!target || busy.value) return
  busy.value = true
  errorMessage.value = ''
  try {
    await deleteManagementQuizQuestion(props.course.id, target.id)
    deleteTarget.value = null
    const loaded = await loadQuiz()
    statusText.value = loaded ? '题目已删除。' : '题目已删除，但配置刷新失败，请重试。'
  } catch (error) {
    const display = describeQuizError(error)
    deleteTarget.value = null
    errorMessage.value = display.message
    activeProtection.value = display.code === 'QUIZ_HAS_ACTIVE_ATTEMPTS'
    statusText.value = '题目删除失败。'
  } finally {
    busy.value = false
  }
}

watch(() => props.course.id, () => { void loadQuiz() })
onMounted(() => { void loadQuiz() })
</script>

<template>
  <section v-if="course.capabilities.canManageQuiz" class="quiz-settings" aria-labelledby="quiz-settings-title">
    <div class="heading">
      <div>
        <h2 id="quiz-settings-title">测验设置</h2>
        <p class="muted">测验配置独立于课程审核，不影响课程发布；允许重复作答，不向学员展示答案解析。</p>
      </div>
      <el-button :loading="loading" :disabled="busy" @click="loadQuiz">重新加载</el-button>
    </div>

    <p class="status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert v-if="errorMessage" type="error" :closable="false" show-icon title="操作失败" :description="errorMessage" />
    <el-alert
      v-if="configConflict"
      type="warning"
      :closable="false"
      show-icon
      title="测验版本冲突"
      description="当前配置草稿已保留。确认放弃草稿后可重新加载最新版本。"
    >
      <el-button type="warning" plain :loading="loading" @click="loadQuiz">重新加载最新配置</el-button>
    </el-alert>
    <el-alert
      v-if="activeProtection"
      type="warning"
      :closable="false"
      show-icon
      title="存在进行中作答"
      description="不能删除题目或增删选项数量；同数量选项、题干、分值和排序仍可编辑。"
    />
    <el-skeleton v-if="loading && !quiz" :rows="6" animated />

    <template v-else-if="quiz">
      <form class="config-form" @submit.prevent="saveConfig">
        <label class="switch-label">
          <input v-model="form.enabled" type="checkbox" :disabled="busy || loading" />
          开启选做测验
        </label>
        <label for="quiz-config-title">测验名称</label>
        <input id="quiz-config-title" v-model="form.title" name="title" type="text" maxlength="200" :disabled="busy || loading" />
        <label for="quiz-config-description">测验说明</label>
        <textarea
          id="quiz-config-description"
          v-model="form.description"
          name="description"
          rows="4"
          maxlength="5000"
          :disabled="busy || loading"
        />
        <div class="config-footer">
          <span class="muted">配置版本 {{ form.version }} · {{ quiz.questionCount }} 题 · 总分 {{ quiz.totalScore }}</span>
          <el-button type="primary" native-type="submit" :loading="busy" :disabled="loading">保存测验配置</el-button>
        </div>
      </form>

      <div class="questions-heading">
        <h3>题目列表</h3>
        <el-button type="primary" :disabled="busy || loading || !quiz.id" @click="openNewQuestion">新增题目</el-button>
      </div>
      <p v-if="!quiz.id" class="muted">请先保存测验配置，再新增题目。</p>
      <el-empty v-if="sortedQuestions.length === 0" description="尚未配置题目" />
      <article v-for="question in sortedQuestions" :key="question.id" class="question-item">
        <div class="question-heading">
          <h4>{{ question.stem }}</h4>
          <div class="question-actions">
            <el-button link type="primary" :disabled="busy" @click="openEditQuestion(question)">编辑</el-button>
            <el-button link type="danger" :disabled="busy" @click="askDelete(question)">删除</el-button>
          </div>
        </div>
        <p class="muted">{{ typeLabels[question.type] }} · {{ question.score }} 分 · 排序 {{ question.sortOrder }} · 版本 {{ question.version }}</p>
        <ul class="option-list">
          <li v-for="option in question.options" :key="option.id">
            <span>{{ option.text }}</span>
            <el-tag v-if="option.correct" type="success" size="small">正确答案</el-tag>
          </li>
        </ul>
      </article>
    </template>

    <QuizQuestionEditor
      v-if="editorOpen"
      :question="editingQuestion"
      :next-sort-order="nextSortOrder"
      :saving="busy"
      :error-message="editorError"
      @save="saveQuestion"
      @cancel="cancelEditor"
    />

    <div v-if="deleteTarget" class="dialog-backdrop" @keydown.esc="!busy && (deleteTarget = null)">
      <section ref="deleteDialog" class="confirm-dialog" role="alertdialog" aria-modal="true" aria-labelledby="delete-question-title">
        <h2 id="delete-question-title">确认删除题目</h2>
        <p>删除“{{ deleteTarget.stem }}”后，已提交作答中的历史题目快照和成绩仍会保留。确认继续？</p>
        <p v-if="activeProtection" class="error">服务端提示存在进行中作答，此时不能删除题目。</p>
        <div class="dialog-actions">
          <el-button :disabled="busy" @click="deleteTarget = null">取消</el-button>
          <el-button type="danger" :loading="busy" @click="confirmDelete">确认删除</el-button>
        </div>
      </section>
    </div>
  </section>
</template>

<style scoped>
.quiz-settings {
  display: grid;
  gap: 18px;
  min-width: 0;
}

.heading,
.questions-heading,
.question-heading,
.config-footer,
.dialog-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.heading h2,
.questions-heading h3,
.question-heading h4 {
  margin: 0;
  color: var(--elp-navy, #101d3f);
}

.heading h2 {
  font-size: 19px;
}

.questions-heading h3,
.question-heading h4 {
  font-size: 15px;
}

.muted,
.status {
  margin: 0;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
  line-height: 1.65;
}

.config-form {
  display: grid;
  gap: 12px;
  padding: 18px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 14px;
  background: var(--elp-surface-soft, #f8fafc);
}

.config-form label {
  color: #334155;
  font-size: 12px;
  font-weight: 600;
}

.config-form input[type='text'],
.config-form textarea {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 10px;
  background: var(--elp-surface, #fff);
  color: var(--elp-text, #172033);
  font-size: 13px;
}

.config-form input[type='text']:focus,
.config-form textarea:focus {
  border-color: #93c5fd;
  outline: 3px solid rgb(37 99 235 / 10%);
}

.switch-label {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
}

.config-footer {
  padding-top: 14px;
  border-top: 1px solid var(--elp-border, #e5eaf2);
}

.question-item {
  display: grid;
  gap: 11px;
  padding: 17px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 14px;
  background: var(--elp-surface, #fff);
  box-shadow: var(--elp-shadow-soft, 0 4px 16px rgb(15 23 42 / 5%));
}

.question-heading {
  align-items: flex-start;
}

.question-heading h4 {
  line-height: 1.7;
  white-space: pre-wrap;
}

.question-actions {
  display: flex;
  flex: 0 0 auto;
  gap: 4px;
}

.option-list {
  display: grid;
  gap: 7px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.option-list li {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 11px;
  border: 1px solid #edf1f6;
  border-radius: 9px;
  background: var(--elp-surface-soft, #f8fafc);
  color: #475569;
  font-size: 12px;
  line-height: 1.6;
  white-space: pre-wrap;
}

.dialog-backdrop {
  position: fixed;
  inset: 0;
  z-index: 2000;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgb(15 23 42 / 46%);
  backdrop-filter: blur(3px);
}

.confirm-dialog {
  width: min(560px, 100%);
  padding: 24px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 18px;
  background: var(--elp-surface, #fff);
  box-shadow: 0 24px 64px rgb(15 23 42 / 20%);
}

.confirm-dialog h2 {
  margin: 0;
  color: var(--elp-navy, #101d3f);
  font-size: 20px;
}

.confirm-dialog p {
  color: var(--elp-muted, #64748b);
  font-size: 13px;
  line-height: 1.75;
}

.dialog-actions {
  justify-content: flex-end;
  margin-top: 20px;
}

.error {
  color: #b91c1c;
}
</style>
