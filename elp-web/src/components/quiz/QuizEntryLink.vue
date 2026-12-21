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
  <section v-if="visible" class="ui-note info quiz-bar" aria-labelledby="quiz-entry-title">
    <div class="quiz-bar-copy">
      <h2 id="quiz-entry-title">课程测验（选做）</h2>
      <p>完成测验，检验学习成果。不要求先看完视频，不影响视频学习和进度保存。</p>
    </div>
    <el-button size="small" class="quiz-bar-action" @click="openQuiz">开始课程测验</el-button>
  </section>
</template>

<style scoped>
/* 设计稿 06 / 07：课程测验（选做）提示条 */
.quiz-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.quiz-bar h2 {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
}

.quiz-bar p {
  margin: 0;
}

.quiz-bar-action {
  flex: none;
}
</style>
