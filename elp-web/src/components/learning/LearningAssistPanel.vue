<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'

import { getLearningAssist } from '@/api/learningAssist'
import type { LearningAssistData, LearningAssistStatus } from '@/api/learning-assist-types'

const props = defineProps<{ courseId: string }>()
const data = ref<LearningAssistData | null>(null)
const loading = ref(false)
const errorMessage = ref('')
let loadToken = 0

const statusLabels: Record<LearningAssistStatus, string> = {
  DISABLED: '学习辅助已禁用',
  PENDING: '学习辅助待处理',
  PROCESSING: '学习辅助处理中',
  READY: '学习辅助已就绪',
  EMPTY: '本课程暂未配置学习辅助内容',
  FAILED: '学习辅助生成失败',
}

async function load(): Promise<void> {
  if (!props.courseId) return
  const token = ++loadToken
  loading.value = true
  errorMessage.value = ''
  try {
    const next = await getLearningAssist(props.courseId)
    // 迟到响应不得覆盖新课程的面板数据（D-045 M16）。
    if (token !== loadToken) return
    data.value = next
  } catch (error) {
    if (token !== loadToken) return
    errorMessage.value = error instanceof Error ? error.message : '学习辅助加载失败'
  } finally {
    if (token === loadToken) loading.value = false
  }
}

watch(
  () => props.courseId,
  () => {
    data.value = null
    void load()
  },
)

onMounted(() => void load())
</script>

<template>
  <section class="assist-panel" aria-labelledby="assist-title" aria-live="polite">
    <h2 id="assist-title">学习辅助</h2>
    <p v-if="loading">正在加载学习辅助……</p>
    <p v-else-if="errorMessage" class="error" role="alert">{{ errorMessage }}</p>
    <p v-else-if="data">{{ statusLabels[data.status] }}</p>

    <template v-if="data?.status === 'READY'">
      <h3>课程摘要</h3>
      <p class="summary">{{ data.summary }}</p>
      <h3>预置问答</h3>
      <details v-for="question in data.questions" :key="question.id" class="question">
        <summary>{{ question.question }}</summary>
        <p>{{ question.answer }}</p>
        <p class="source">来源：{{ question.source.title }}</p>
      </details>
      <p class="disclaimer">{{ data.disclaimer }}</p>
    </template>
  </section>
</template>

<style scoped>
.assist-panel {
  display: grid;
  gap: 10px;
}

.assist-panel h2,
.assist-panel h3 {
  margin: 0;
}

.summary,
.question p,
.source,
.disclaimer {
  margin: 0;
  white-space: pre-wrap;
}

.question {
  padding: 10px 12px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #fff;
}

.question summary {
  cursor: pointer;
  font-weight: 600;
}

.source,
.disclaimer {
  color: #6b7280;
  font-size: 12px;
}

.error {
  margin: 0;
  color: #b91c1c;
}
</style>
