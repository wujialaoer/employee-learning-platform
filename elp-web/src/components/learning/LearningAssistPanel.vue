<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'

import { getLearningAssist } from '@/api/learningAssist'
import type { LearningAssistData, LearningAssistStatus } from '@/api/learning-assist-types'

const props = defineProps<{
  courseId: string
}>()
const emit = defineEmits<{ seek: [videoId: string, startSec: number] }>()
const data = ref<LearningAssistData | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const activeTab = ref<'summary' | 'questions'>('summary')
let loadToken = 0

const statusLabels: Record<LearningAssistStatus, string> = {
  DISABLED: '学习辅助已禁用',
  PENDING: '学习辅助待处理',
  PROCESSING: '学习辅助处理中',
  READY: '学习辅助已就绪',
  EMPTY: '本课程暂未配置学习辅助内容',
  FAILED: '学习辅助生成失败',
}

function formatTime(value: number): string {
  const total = Math.max(0, Math.floor(value))
  const minutes = Math.floor(total / 60).toString().padStart(2, '0')
  const seconds = (total % 60).toString().padStart(2, '0')
  return `${minutes}:${seconds}`
}

async function load(): Promise<void> {
  if (!props.courseId) return
  const token = ++loadToken
  loading.value = true
  errorMessage.value = ''
  try {
    const next = await getLearningAssist(props.courseId)
    if (token !== loadToken) return
    data.value = next
    activeTab.value = 'summary'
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
  <!-- 设计稿 07 右栏“AI 学习”：子 Tab（课程摘要 / 预置问答）+ 内容块 + 提示；“AI 学习”标题由侧栏 Tab 提供 -->
  <section class="assist-panel" aria-labelledby="assist-title" aria-live="polite">
    <h2 id="assist-title" class="sr-only">AI 学习辅助</h2>

    <div v-if="loading" class="ui-empty" role="status">正在加载学习辅助……</div>
    <p v-else-if="errorMessage" class="ui-note err" role="alert">{{ errorMessage }}</p>

    <template v-else-if="data">
      <div v-if="data.status === 'READY'" class="assist-tabs" role="tablist" aria-label="学习辅助内容">
        <button
          id="assist-tab-summary"
          type="button"
          role="tab"
          aria-controls="assist-panel-summary"
          :aria-selected="activeTab === 'summary' ? 'true' : 'false'"
          :class="{ on: activeTab === 'summary' }"
          @click="activeTab = 'summary'"
        >课程摘要</button>
        <button
          id="assist-tab-questions"
          type="button"
          role="tab"
          aria-controls="assist-panel-questions"
          :aria-selected="activeTab === 'questions' ? 'true' : 'false'"
          :class="{ on: activeTab === 'questions' }"
          @click="activeTab = 'questions'"
        >预置问答</button>
      </div>

      <!-- 两个面板同时保留在文档中（v-show），未激活的仅隐藏 -->
      <div v-show="data.status === 'READY'" class="assist-body">
        <div
          v-show="activeTab === 'summary'"
          id="assist-panel-summary"
          class="assist-block"
          role="tabpanel"
          aria-labelledby="assist-tab-summary"
        >
          <b>课程摘要</b>
          <span class="summary">{{ data.summary }}</span>
        </div>

        <div
          v-show="activeTab === 'questions'"
          id="assist-panel-questions"
          class="assist-block"
          role="tabpanel"
          aria-labelledby="assist-tab-questions"
        >
          <b>预置问答</b>
          <details v-for="question in data.questions" :key="question.id" class="question">
            <summary>{{ question.question }}</summary>
            <div class="answer">
              {{ question.answer }}
              <div class="source">
                来源：{{ question.source.title }}
                <button
                  v-if="question.source.startSec !== undefined"
                  type="button"
                  class="source-time"
                  :aria-label="`跳到 ${question.source.title} 的 ${formatTime(question.source.startSec)}`"
                  @click="emit('seek', question.source.videoId, question.source.startSec)"
                >
                  {{ formatTime(question.source.startSec) }}{{ question.source.endSec !== undefined ? `–${formatTime(question.source.endSec)}` : '' }}
                </button>
              </div>
            </div>
          </details>
          <p v-if="data.questions.length === 0" class="assist-empty-copy">暂无预置问答。</p>
        </div>
      </div>

      <div v-if="data.status !== 'READY'" class="assist-state" role="status">
        <p>{{ statusLabels[data.status] }}</p>
        <span>学习辅助失败不会影响视频播放与进度保存</span>
      </div>

      <p v-if="data.disclaimer" class="assist-tip">{{ data.disclaimer }}</p>
    </template>
  </section>
</template>

<style scoped>
/* 设计稿 07 / assets/ui.css：.subtabs、.qa、.ai-tip */
.assist-panel {
  min-width: 0;
}

.assist-tabs {
  display: flex;
  gap: 18px;
  padding: 12px 16px 0;
}

.assist-tabs button {
  position: relative;
  padding: 0 0 8px;
  border: 0;
  background: transparent;
  color: var(--elp-muted);
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}

.assist-tabs button:hover {
  color: var(--elp-text);
}

.assist-tabs button.on {
  color: var(--elp-primary);
  font-weight: 600;
}

.assist-tabs button.on::after {
  position: absolute;
  right: 0;
  bottom: 0;
  left: 0;
  height: 2px;
  border-radius: 2px;
  background: var(--elp-primary);
  content: '';
}

.assist-tabs button:focus-visible {
  outline: 2px solid var(--elp-primary);
  outline-offset: 2px;
}

.assist-block {
  padding: 10px 16px;
  border-bottom: 1px solid var(--elp-hairline-row);
  color: var(--elp-text-secondary);
  font-size: 13px;
  line-height: 1.7;
}

.assist-block > b {
  display: block;
  margin-bottom: 4px;
  color: var(--elp-text);
  font-weight: 500;
}

.summary,
.answer,
.assist-empty-copy {
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.question {
  border-bottom: 1px solid var(--elp-hairline-row);
}

.question:last-of-type {
  border-bottom: 0;
}

.question summary {
  padding: 10px 0;
  color: var(--elp-text);
  font-size: 13px;
  cursor: pointer;
}

.question summary:focus-visible {
  outline: 2px solid var(--elp-primary);
  outline-offset: 2px;
}

.answer {
  padding: 0 0 12px;
  color: var(--elp-text-secondary);
  font-size: 13px;
  line-height: 1.7;
}

.source {
  margin-top: 6px;
  color: var(--elp-muted);
  font-size: 12px;
}

.source-time {
  padding: 0 2px;
  border: 0;
  background: transparent;
  color: var(--elp-primary);
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}

.source-time:hover {
  color: var(--elp-primary-dark);
  text-decoration: underline;
}

.source-time:focus-visible {
  outline: 2px solid var(--elp-primary);
  outline-offset: 2px;
}

.assist-empty-copy {
  padding: 4px 0 6px;
  color: var(--elp-muted);
  font-size: 13px;
}

.assist-state {
  display: grid;
  gap: 6px;
  padding: 22px 16px;
  text-align: center;
}

.assist-state p {
  margin: 0;
  color: var(--elp-text);
  font-size: 13px;
}

.assist-state span {
  color: var(--elp-muted);
  font-size: 12px;
  line-height: 1.6;
}

.assist-tip {
  margin: 0;
  padding: 10px 16px;
  border-top: 1px solid var(--elp-hairline-row);
  color: var(--elp-muted);
  font-size: 12px;
  line-height: 1.6;
}
</style>
