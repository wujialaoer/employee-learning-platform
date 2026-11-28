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
  <section v-if="visible" class="quiz-entry" aria-labelledby="quiz-entry-title">
    <div>
      <h2 id="quiz-entry-title">课程测验（选做）</h2>
      <p>完成测验，检验学习成果。不要求先看完视频，不影响视频学习和进度保存。</p>
    </div>
    <el-button type="primary" plain @click="openQuiz">开始课程测验</el-button>
  </section>
</template>

<style scoped>
.quiz-entry {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 16px 18px;
  border: 1px solid #bfdbfe;
  border-radius: 10px;
  background: #eff6ff;
}

.quiz-entry h2 {
  margin: 0 0 6px;
  font-size: 18px;
}

.quiz-entry p {
  margin: 0;
  color: #4b5563;
  font-size: 14px;
}
</style>
