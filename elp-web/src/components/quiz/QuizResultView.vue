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
  <section class="ui-card result-view" aria-labelledby="quiz-result-title">
    <div class="ui-card-h">
      <h2 id="quiz-result-title">测验结果</h2>
      <span class="ui-meta">交卷时间：{{ formatDateTime(props.result.submittedAt) }}</span>
    </div>

    <div class="ui-card-b">
      <div class="scorebox">
        <div class="score" aria-label="测验得分">
          <b>{{ props.result.score }}</b>
          <span>/ {{ props.result.totalScore }} 分</span>
        </div>
        <p class="ui-hint score-hint">
          以下仅展示本人所选答案和每题得分。测验成绩不改变视频学习状态。
        </p>
      </div>
    </div>

    <ol class="qres">
      <li
        v-for="(question, index) in props.result.questionResults"
        :key="question.questionId"
        class="question-result"
      >
        <div class="qh">
          <span class="qnum" aria-hidden="true">{{ String(index + 1).padStart(2, '0') }}</span>
          <div class="qcopy">
            <h3>{{ question.stem }}</h3>
            <p>{{ typeLabels[question.type] }} · {{ question.totalScore }} 分</p>
          </div>
          <span class="sc" :class="{ zero: question.score === 0 }">
            {{ question.score }} / {{ question.totalScore }} 分
          </span>
        </div>
        <div class="ans">
          <span class="lb">本人答案</span>
          <div class="tx">
            <template v-if="question.selectedOptions.length > 0">
              <div
                v-for="option in question.selectedOptions"
                :key="option.optionId"
              >
                {{ option.text }}
              </div>
            </template>
            <span v-else class="none">未作答</span>
          </div>
        </div>
      </li>
    </ol>

    <div class="result-actions">
      <el-button v-if="props.courseId" @click="emit('backToCourse')">返回课程</el-button>
      <el-button @click="emit('backToCenter')">返回测验中心</el-button>
      <span class="ui-sp"></span>
      <el-button type="primary" @click="emit('retake')">重新作答</el-button>
    </div>
  </section>
</template>

<style scoped>
.result-view {
  min-width: 0;
}

.scorebox {
  display: flex;
  align-items: center;
  gap: 24px;
  padding: 4px 0 16px;
  border-bottom: 1px solid var(--elp-hairline);
}

.score {
  display: flex;
  flex: 0 0 auto;
  align-items: baseline;
  gap: 6px;
}

.score b {
  color: var(--elp-primary);
  font-size: 44px;
  font-variant-numeric: tabular-nums;
  font-weight: 600;
  line-height: 1;
}

.score span {
  color: var(--elp-muted);
  font-size: 15px;
}

.score-hint {
  margin: 0;
  line-height: 1.8;
}

.qres {
  margin: 0;
  padding: 0 20px;
  list-style: none;
}

.question-result {
  padding: 16px 0;
  border-bottom: 1px solid var(--elp-hairline-row);
}

.question-result:last-child {
  border-bottom: 0;
}

.qh {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}

.qnum {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 30px;
  height: 30px;
  border-radius: var(--elp-radius-md);
  background: var(--elp-primary-soft);
  color: var(--elp-primary);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  font-weight: 600;
}

.qcopy {
  min-width: 0;
}

.qcopy h3 {
  margin: 0;
  color: var(--elp-text);
  font-size: 14px;
  font-weight: 500;
  line-height: 1.5;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.qcopy p {
  margin: 4px 0 0;
  color: var(--elp-muted);
  font-size: 12px;
}

.sc {
  margin-left: auto;
  color: var(--elp-text);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  font-weight: 600;
  white-space: nowrap;
}

.sc.zero {
  color: var(--elp-muted);
}

.ans {
  display: flex;
  gap: 12px;
  margin: 10px 0 0 42px;
  font-size: 13px;
}

.ans .lb {
  flex: none;
  color: var(--elp-muted);
}

.ans .tx {
  color: var(--elp-text);
  line-height: 1.7;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.ans .none {
  color: var(--elp-muted);
}

.result-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 16px 20px;
  border-top: 1px solid var(--elp-hairline);
}

@media (max-width: 640px) {
  .scorebox {
    align-items: flex-start;
    flex-direction: column;
    gap: 12px;
  }

  .qh {
    flex-wrap: wrap;
  }

  .sc {
    margin-left: 42px;
  }
}
</style>
