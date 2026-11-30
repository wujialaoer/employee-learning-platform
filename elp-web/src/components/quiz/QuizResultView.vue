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
.result-view {
  display: grid;
  gap: 18px;
  min-width: 0;
}

.result-heading,
.question-heading,
.actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.result-heading {
  padding: 22px;
  border: 1px solid #dbeafe;
  border-radius: 16px;
  background:
    radial-gradient(circle at 92% 10%, rgb(96 165 250 / 18%), transparent 34%),
    linear-gradient(135deg, #eff6ff, #fff);
}

.result-heading h2 {
  margin: 0;
  color: var(--elp-navy, #101d3f);
  font-size: 22px;
}

.score {
  display: flex;
  align-items: baseline;
  padding: 12px 18px;
  border: 1px solid #bfdbfe;
  border-radius: 13px;
  background: #fff;
  color: var(--elp-primary-dark, #1d4ed8);
  box-shadow: 0 8px 20px rgb(37 99 235 / 10%);
}

.score strong {
  font-size: 34px;
  line-height: 1;
}

.score span {
  color: var(--elp-muted, #64748b);
  font-size: 13px;
}

.muted,
.notice {
  margin: 5px 0 0;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
  line-height: 1.65;
}

.notice {
  margin: 0;
  padding: 12px 14px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 11px;
  background: var(--elp-surface-soft, #f8fafc);
}

.question-results {
  display: grid;
  gap: 14px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.question-result {
  display: grid;
  gap: 10px;
  padding: 18px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 14px;
  background: var(--elp-surface, #fff);
  box-shadow: var(--elp-shadow-soft, 0 4px 16px rgb(15 23 42 / 5%));
}

.question-heading h3 {
  margin: 0;
  color: var(--elp-text, #172033);
  font-size: 15px;
  line-height: 1.7;
  white-space: pre-wrap;
}

.question-score {
  flex: 0 0 auto;
  padding: 4px 9px;
  border-radius: 999px;
  background: var(--elp-primary-soft, #eff6ff);
  color: var(--elp-primary-dark, #1d4ed8);
  font-size: 12px;
  font-weight: 650;
}

.selected-answer {
  margin-top: 2px;
  padding: 13px 14px;
  border: 1px solid #edf1f6;
  border-radius: 10px;
  background: var(--elp-surface-soft, #f8fafc);
}

.selected-answer ul {
  margin: 8px 0 0;
  padding-left: 20px;
  color: #334155;
  font-size: 13px;
  line-height: 1.75;
  white-space: pre-wrap;
}

.answer-label {
  color: #334155;
  font-size: 12px;
  font-weight: 650;
}

.actions {
  justify-content: flex-start;
}

@media (max-width: 640px) {
  .result-heading {
    align-items: flex-start;
    flex-direction: column;
    padding: 18px;
  }
}
</style>
