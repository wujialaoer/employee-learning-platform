<script setup lang="ts">
import { nextTick, onMounted, reactive, ref } from 'vue'

import type {
  ManagementQuizQuestion,
  QuizOptionInput,
  QuizQuestionInput,
  QuizQuestionType,
} from '@/api/quizzes'

const props = defineProps<{
  question: ManagementQuizQuestion | null
  nextSortOrder: number
  saving: boolean
  errorMessage: string
}>()

const emit = defineEmits<{
  save: [payload: QuizQuestionInput & { version?: number }]
  cancel: []
}>()

const stemInput = ref<HTMLInputElement | null>(null)
const validationError = ref('')
const id = `quiz-question-${props.question?.id ?? 'new'}`
const draft = reactive<QuizQuestionInput & { version?: number }>({
  type: props.question?.type ?? 'SINGLE_CHOICE',
  stem: props.question?.stem ?? '',
  score: props.question?.score ?? 10,
  sortOrder: props.question?.sortOrder ?? props.nextSortOrder,
  options: props.question
    ? props.question.options.map((option) => ({ text: option.text, correct: option.correct }))
    : [
      { text: '选项 A', correct: false },
      { text: '选项 B', correct: true },
    ],
})

function setType(type: QuizQuestionType): void {
  draft.type = type
  if (type === 'TRUE_FALSE') {
    const correctIndex = Math.max(0, draft.options.findIndex((option) => option.correct))
    draft.options = [
      { text: '正确', correct: correctIndex === 0 },
      { text: '错误', correct: correctIndex !== 0 },
    ]
  } else if (draft.options.length === 2 && draft.options[0]?.text === '正确') {
    draft.options = [
      { text: '选项 A', correct: false },
      { text: '选项 B', correct: true },
    ]
  }
  validationError.value = ''
}

function setCorrect(index: number, correct: boolean): void {
  if (draft.type === 'MULTIPLE_CHOICE') {
    draft.options[index] = { ...draft.options[index], correct }
    return
  }
  draft.options = draft.options.map((option, optionIndex) => ({ ...option, correct: optionIndex === index }))
  validationError.value = ''
}

function updateOption(index: number, patch: Partial<QuizOptionInput>): void {
  draft.options[index] = { ...draft.options[index], ...patch }
  validationError.value = ''
}

function addOption(): void {
  if (draft.type === 'TRUE_FALSE' || draft.options.length >= 8) return
  draft.options.push({ text: `选项 ${String.fromCharCode(65 + draft.options.length)}`, correct: false })
  validationError.value = ''
}

function removeOption(index: number): void {
  if (draft.type === 'TRUE_FALSE' || draft.options.length <= 2) return
  draft.options.splice(index, 1)
  validationError.value = ''
}

function validate(): boolean {
  if (!draft.stem.trim()) {
    validationError.value = '请填写题干。'
    return false
  }
  if (draft.stem.trim().length > 5000) {
    validationError.value = '题干不能超过 5000 个字符。'
    return false
  }
  if (!Number.isInteger(draft.score) || draft.score <= 0) {
    validationError.value = '题目分值必须为正整数。'
    return false
  }
  if (!Number.isInteger(draft.sortOrder) || draft.sortOrder < 0) {
    validationError.value = '排序必须为非负整数。'
    return false
  }
  if (draft.options.length < 2 || draft.options.some((option) => !option.text.trim())) {
    validationError.value = '请至少填写两个非空选项。'
    return false
  }
  if (draft.options.some((option) => option.text.trim().length > 1000)) {
    validationError.value = '选项文本不能超过 1000 个字符。'
    return false
  }
  const correctCount = draft.options.filter((option) => option.correct).length
  if (draft.type !== 'MULTIPLE_CHOICE' && correctCount !== 1) {
    validationError.value = '单选题和判断题必须且只能设置一个正确答案。'
    return false
  }
  if (draft.type === 'MULTIPLE_CHOICE' && correctCount < 1) {
    validationError.value = '多选题至少需要设置一个正确答案。'
    return false
  }
  if (draft.type === 'TRUE_FALSE' && (
    draft.options.length !== 2 || draft.options[0]?.text.trim() !== '正确' || draft.options[1]?.text.trim() !== '错误'
  )) {
    validationError.value = '判断题必须使用“正确 / 错误”两个选项。'
    return false
  }
  validationError.value = ''
  return true
}

function submit(): void {
  if (props.saving || !validate()) return
  emit('save', {
    type: draft.type,
    stem: draft.stem.trim(),
    score: draft.score,
    sortOrder: draft.sortOrder,
    options: draft.options.map((option) => ({ text: option.text.trim(), correct: option.correct })),
    ...(props.question ? { version: props.question.version } : {}),
  })
}

onMounted(async () => {
  await nextTick()
  stemInput.value?.focus()
})
</script>

<template>
  <section class="editor-backdrop" @keydown.esc="!saving && emit('cancel')">
    <form class="question-editor" role="dialog" aria-modal="true" :aria-labelledby="`${id}-title`" novalidate @submit.prevent="submit">
      <h2 :id="`${id}-title`">{{ props.question ? '编辑题目' : '新增题目' }}</h2>
      <p class="muted">题干、选项和说明均按纯文本展示；判断题固定使用“正确 / 错误”。</p>

      <label :for="`${id}-type`">题目类型</label>
      <select :id="`${id}-type`" v-model="draft.type" :disabled="saving" @change="setType(draft.type)">
        <option value="SINGLE_CHOICE">单选题</option>
        <option value="MULTIPLE_CHOICE">多选题</option>
        <option value="TRUE_FALSE">判断题</option>
      </select>

      <label :for="`${id}-stem`">题干</label>
      <textarea
        :id="`${id}-stem`"
        ref="stemInput"
        v-model="draft.stem"
        name="stem"
        rows="4"
        maxlength="5000"
        :disabled="saving"
        :aria-invalid="!!validationError"
        :aria-describedby="`${id}-feedback`"
      ></textarea>

      <div class="number-fields">
        <div>
          <label :for="`${id}-score`">分值</label>
          <input :id="`${id}-score`" v-model.number="draft.score" name="score" type="number" min="1" step="1" :disabled="saving" />
        </div>
        <div>
          <label :for="`${id}-sort`">排序</label>
          <input :id="`${id}-sort`" v-model.number="draft.sortOrder" name="sortOrder" type="number" min="0" step="1" :disabled="saving" />
        </div>
      </div>

      <fieldset class="option-editor">
        <legend>选项与正确答案</legend>
        <p class="muted">{{ draft.type === 'MULTIPLE_CHOICE' ? '可勾选一个或多个正确答案。' : '请选择一个正确答案。' }}</p>
        <div v-for="(option, index) in draft.options" :key="index" class="option-row">
          <input
            v-if="draft.type === 'MULTIPLE_CHOICE'"
            type="checkbox"
            :name="`${id}-correct-${index}`"
            :checked="option.correct"
            :disabled="saving"
            :aria-label="`选项 ${index + 1} 为正确答案`"
            @change="setCorrect(index, ($event.target as HTMLInputElement).checked)"
          />
          <input
            v-else
            type="radio"
            :name="`${id}-correct`"
            :checked="option.correct"
            :disabled="saving"
            :aria-label="`选项 ${index + 1} 为正确答案`"
            @change="setCorrect(index, true)"
          />
          <input
            v-model="option.text"
            type="text"
            :name="`${id}-option-${index}`"
            maxlength="1000"
            :disabled="saving || draft.type === 'TRUE_FALSE'"
            :aria-label="`选项 ${index + 1} 文本`"
            @input="updateOption(index, { text: option.text })"
          />
          <span>正确答案</span>
          <el-button
            v-if="draft.type !== 'TRUE_FALSE'"
            type="danger"
            link
            :disabled="saving || draft.options.length <= 2"
            @click="removeOption(index)"
          >移除</el-button>
        </div>
        <el-button v-if="draft.type !== 'TRUE_FALSE'" type="primary" plain :disabled="saving || draft.options.length >= 8" @click="addOption">
          添加选项
        </el-button>
      </fieldset>

      <p :id="`${id}-feedback`" v-if="validationError || props.errorMessage" class="feedback error" role="alert">
        {{ validationError || props.errorMessage }}
      </p>
      <div class="editor-actions">
        <el-button :disabled="saving" @click="emit('cancel')">取消</el-button>
        <el-button type="primary" native-type="submit" :loading="saving">{{ props.question ? '保存题目' : '新增题目' }}</el-button>
      </div>
    </form>
  </section>
</template>

<style scoped>
.editor-backdrop {
  position: fixed;
  inset: 0;
  z-index: 2100;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgb(15 23 42 / 48%);
  backdrop-filter: blur(4px);
}

.question-editor {
  display: grid;
  gap: 12px;
  width: min(760px, 100%);
  max-height: calc(100vh - 40px);
  overflow-y: auto;
  padding: 24px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 18px;
  background: var(--elp-surface, #fff);
  box-shadow: 0 24px 64px rgb(15 23 42 / 22%);
}

.question-editor h2 {
  margin: 0;
  color: var(--elp-navy, #101d3f);
  font-size: 21px;
}

.question-editor label,
.option-editor legend {
  color: #334155;
  font-size: 12px;
  font-weight: 650;
}

.question-editor input[type='text'],
.question-editor textarea,
.question-editor select,
.number-fields input {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 10px;
  background: var(--elp-surface, #fff);
  color: var(--elp-text, #172033);
  font-size: 13px;
}

.question-editor input[type='text']:focus,
.question-editor textarea:focus,
.question-editor select:focus,
.number-fields input:focus {
  border-color: #93c5fd;
  outline: 3px solid rgb(37 99 235 / 10%);
}

.number-fields {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
}

.number-fields div {
  display: grid;
  gap: 7px;
}

.option-editor {
  display: grid;
  gap: 10px;
  margin: 4px 0 0;
  padding: 15px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 13px;
  background: var(--elp-surface-soft, #f8fafc);
}

.option-row {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto auto;
  align-items: center;
  gap: 9px;
}

.option-row > span {
  color: var(--elp-muted, #64748b);
  font-size: 11px;
}

.muted {
  margin: 0;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
  line-height: 1.65;
}

.feedback {
  margin: 0;
  padding: 9px 11px;
  border: 1px solid #fecaca;
  border-radius: 9px;
  background: #fef2f2;
  font-size: 12px;
  line-height: 1.6;
}

.error {
  color: #b91c1c;
}

.editor-actions {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding-top: 14px;
  border-top: 1px solid var(--elp-border, #e5eaf2);
}

@media (max-width: 640px) {
  .question-editor {
    padding: 18px;
  }

  .number-fields {
    grid-template-columns: 1fr;
  }

  .option-row {
    grid-template-columns: auto minmax(0, 1fr) auto;
  }

  .option-row > span {
    display: none;
  }
}
</style>
