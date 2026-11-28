<script setup lang="ts">
import type { QuizQuestionType, QuizResultData } from '@/api/quizzes'

const props = defineProps<{
  result: QuizResultData
  courseId: string
}>()

const emit = defineEmits<{
  retake: []
  backToCourse: []
  backToCenter: []
}>()

const typeLabels: Record<QuizQuestionType, string> = {
  SINGLE_CHOICE: '单选题',
  MULTIPLE_CHOICE: '多选题',
  TRUE_FALSE: '判断题',
}

function formatDateTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false,
  }).format(date)
}
</script>

<template>
  <section class="result-view" aria-labelledby="quiz-result-title">
    <header class="result-heading">
      <div>
        <h2 id="quiz-result-title">测验结果</h2>
        <p class="muted">交卷时间：{{ formatDateTime(props.result.submittedAt) }}</p>
      </div>
      <div class="score" aria-label="测验得分">
        <strong>{{ props.result.score }}</strong>
        <span> / {{ props.result.totalScore }} 分</span>
      </div>
    </header>

    <p class="notice">以下仅展示本人所选答案和每题得分。测验成绩不改变视频学习状态。</p>

    <ol class="question-results">
      <li v-for="question in props.result.questionResults" :key="question.questionId" class="question-result">
        <div class="question-heading">
          <h3>{{ question.stem }}</h3>
          <span class="question-score">{{ question.score }} / {{ question.totalScore }} 分</span>
        </div>
        <p class="muted">{{ typeLabels[question.type] }}</p>
        <div class="selected-answer">
          <span class="answer-label">本人答案</span>
          <ul v-if="question.selectedOptions.length > 0">
            <li v-for="option in question.selectedOptions" :key="option.optionId">{{ option.text }}</li>
          </ul>
          <p v-else class="muted">未作答</p>
        </div>
      </li>
    </ol>

    <div class="actions">
      <el-button v-if="props.courseId" @click="emit('backToCourse')">返回课程</el-button>
      <el-button v-else @click="emit('backToCenter')">返回测验中心</el-button>
      <el-button v-if="props.courseId" type="primary" @click="emit('retake')">重新作答</el-button>
    </div>
  </section>
</template>

<style scoped>
.result-view { display: grid; gap: 18px; }
.result-heading, .question-heading, .actions { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; }
.result-heading h2 { margin: 0; }
.score { padding: 12px 18px; border-radius: 10px; background: #ecf5ff; color: #1d4ed8; }
.score strong { font-size: 30px; }
.muted, .notice { margin: 4px 0 0; color: #6b7280; font-size: 13px; }
.notice { padding: 12px 14px; border-radius: 8px; background: #f9fafb; }
.question-results { display: grid; gap: 14px; margin: 0; padding-left: 24px; }
.question-result { padding: 16px; border: 1px solid #e5e7eb; border-radius: 10px; background: #fff; }
.question-heading h3 { margin: 0; font-size: 16px; white-space: pre-wrap; }
.question-score { flex: 0 0 auto; color: #1d4ed8; font-weight: 600; }
.selected-answer { margin-top: 12px; padding: 12px; border-radius: 8px; background: #f9fafb; }
.selected-answer ul { margin: 8px 0 0; padding-left: 22px; white-space: pre-wrap; }
.answer-label { font-weight: 600; }
.actions { justify-content: flex-start; }
</style>
