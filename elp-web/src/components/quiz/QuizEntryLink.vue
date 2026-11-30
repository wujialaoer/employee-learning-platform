<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'

const props = defineProps<{
  courseId: string
  show: boolean
}>()

const router = useRouter()
const visible = computed(() => props.show && props.courseId.length > 0)

function openQuiz(): void {
  if (!visible.value) return
  void router.push({ path: '/quizzes/attempts/new', query: { courseId: props.courseId } })
}
</script>

<template>
  <section v-if="visible" class="quiz-entry surface-panel" aria-labelledby="quiz-entry-title">
    <span class="quiz-entry-icon" aria-hidden="true">
      <svg viewBox="0 0 24 24">
        <path d="M9 4h6M8 6H6.5A1.5 1.5 0 0 0 5 7.5v12A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5v-12A1.5 1.5 0 0 0 17.5 6H16M9 3h6v4H9V3Z" />
        <path d="m8.5 13 2 2 4.5-4.5" />
      </svg>
    </span>
    <div class="quiz-entry-copy">
      <h2 id="quiz-entry-title">课程测验（选做）</h2>
      <p>完成测验，检验学习成果。不要求先看完视频，不影响视频学习和进度保存。</p>
    </div>
    <el-button type="primary" plain class="quiz-entry-action" @click="openQuiz">
      开始课程测验
    </el-button>
  </section>
</template>

<style scoped>
.quiz-entry {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 14px;
  padding: 14px 16px;
  border-color: #d7e4fb;
  background: linear-gradient(110deg, var(--elp-primary-soft), var(--elp-surface) 72%);
}

.quiz-entry-icon {
  display: grid;
  width: 42px;
  height: 42px;
  flex: 0 0 auto;
  place-items: center;
  border: 1px solid #dbeafe;
  border-radius: 12px;
  background: var(--elp-surface);
  color: var(--elp-primary-dark);
  box-shadow: 0 4px 12px rgb(37 99 235 / 8%);
}

.quiz-entry-icon svg {
  width: 22px;
  height: 22px;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.7;
}

.quiz-entry-copy {
  min-width: 0;
  flex: 1;
}

.quiz-entry h2 {
  margin: 0;
  color: var(--elp-navy);
  font-size: 16px;
  line-height: 1.45;
}

.quiz-entry p {
  margin: 4px 0 0;
  color: var(--elp-muted);
  font-size: 12px;
  line-height: 1.65;
}

.quiz-entry-action {
  flex: 0 0 auto;
}

@media (max-width: 560px) {
  .quiz-entry {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .quiz-entry-copy {
    min-width: calc(100% - 58px);
  }

  .quiz-entry-action {
    width: calc(100% - 56px);
    margin-left: 56px;
  }
}
</style>
