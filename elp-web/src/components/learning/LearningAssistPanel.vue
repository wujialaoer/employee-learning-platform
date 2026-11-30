<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'

import { getLearningAssist } from '@/api/learningAssist'
import type { LearningAssistData, LearningAssistStatus } from '@/api/learning-assist-types'

const props = defineProps<{
  courseId: string
  variant?: 'light' | 'dark'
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
  <section
    class="assist-panel"
    :class="{ 'assist-panel--dark': variant === 'dark' }"
    aria-labelledby="assist-title"
    aria-live="polite"
  >
    <div class="assist-heading">
      <span class="assist-icon" aria-hidden="true">✦</span>
      <div>
        <h2 id="assist-title">AI 学习辅助</h2>
        <p v-if="data" class="assist-status">{{ statusLabels[data.status] }}</p>
      </div>
    </div>

    <div v-if="loading" class="assist-loading" role="status">
      <span class="loading-orbit" aria-hidden="true"></span>
      <p>正在加载学习辅助……</p>
    </div>
    <p v-else-if="errorMessage" class="error" role="alert">{{ errorMessage }}</p>

    <template v-else-if="data">
      <div v-if="data.status === 'READY'" class="assist-tabs" role="tablist" aria-label="学习辅助内容">
        <button
          type="button"
          role="tab"
          :aria-selected="activeTab === 'summary' ? 'true' : 'false'"
          :class="{ active: activeTab === 'summary' }"
          @click="activeTab = 'summary'"
        >课程摘要</button>
        <button
          type="button"
          role="tab"
          :aria-selected="activeTab === 'questions' ? 'true' : 'false'"
          :class="{ active: activeTab === 'questions' }"
          @click="activeTab = 'questions'"
        >预置问答</button>
      </div>

      <div v-show="data.status === 'READY' && activeTab === 'summary'" class="assist-tab-panel" role="tabpanel">
        <p class="summary">{{ data.summary }}</p>
      </div>

      <div v-show="data.status === 'READY' && activeTab === 'questions'" class="assist-tab-panel" role="tabpanel">
        <details v-for="question in data.questions" :key="question.id" class="question">
          <summary>
            <span>{{ question.question }}</span>
            <span class="question-arrow" aria-hidden="true">⌄</span>
          </summary>
          <p>{{ question.answer }}</p>
          <p class="source">
            来源：{{ question.source.title }}
            <button
              v-if="question.source.startSec !== undefined"
              type="button"
              class="source-time"
              @click="emit('seek', question.source.videoId, question.source.startSec)"
            >
              {{ formatTime(question.source.startSec) }}{{ question.source.endSec !== undefined ? `–${formatTime(question.source.endSec)}` : '' }}
            </button>
          </p>
        </details>
        <p v-if="data.questions.length === 0" class="assist-empty-copy">暂无预置问答。</p>
      </div>

      <div v-if="data.status !== 'READY'" class="assist-state">
        <svg class="assist-illustration" viewBox="0 0 96 84" fill="none" aria-hidden="true">
          <path d="M20 31 48 18l28 13v34L48 78 20 65V31Z" fill="currentColor" opacity=".12" />
          <path d="m20 31 28 13 28-13M48 44v34" stroke="currentColor" stroke-width="2" stroke-linejoin="round" opacity=".55" />
          <path d="M34 26v-9c0-4 3-7 7-7h14c4 0 7 3 7 7v9" stroke="currentColor" stroke-width="2" stroke-linecap="round" opacity=".45" />
          <circle cx="39" cy="43" r="3" fill="currentColor" opacity=".65" />
          <circle cx="57" cy="43" r="3" fill="currentColor" opacity=".65" />
          <path d="M42 53c4 3 8 3 12 0" stroke="currentColor" stroke-width="2" stroke-linecap="round" opacity=".55" />
        </svg>
        <p>{{ statusLabels[data.status] }}</p>
        <span>学习辅助失败不会影响视频播放与进度保存</span>
      </div>

      <p v-if="data.disclaimer" class="disclaimer">{{ data.disclaimer }}</p>
    </template>
  </section>
</template>

<style scoped>
.assist-panel {
  --assist-text: #172033;
  --assist-muted: #64748b;
  --assist-border: #e5eaf2;
  --assist-surface: #fff;
  --assist-soft: #f8fafc;
  display: grid;
  gap: 13px;
  color: var(--assist-text);
}

.assist-panel--dark {
  --assist-text: #e2e8f0;
  --assist-muted: #94a3b8;
  --assist-border: rgb(148 163 184 / 14%);
  --assist-surface: rgb(255 255 255 / 3%);
  --assist-soft: rgb(255 255 255 / 4%);
}

.assist-heading {
  display: flex;
  align-items: center;
  gap: 10px;
}

.assist-icon {
  display: grid;
  flex: 0 0 auto;
  width: 32px;
  height: 32px;
  place-items: center;
  border: 1px solid rgb(96 165 250 / 20%);
  border-radius: 10px;
  background: rgb(37 99 235 / 14%);
  color: #60a5fa;
  font-size: 16px;
}

.assist-heading h2 {
  margin: 0;
  font-size: 14px;
}

.assist-status {
  margin: 3px 0 0;
  color: var(--assist-muted);
  font-size: 10px;
}

.assist-loading,
.assist-state {
  display: grid;
  justify-items: center;
  gap: 8px;
  padding: 28px 16px;
  border: 1px dashed var(--assist-border);
  border-radius: 12px;
  background: var(--assist-soft);
  color: var(--assist-muted);
  text-align: center;
}

.assist-loading p,
.assist-state p {
  margin: 0;
  color: var(--assist-text);
  font-size: 12px;
}

.assist-state span {
  font-size: 10px;
  line-height: 1.6;
}

.loading-orbit {
  width: 28px;
  height: 28px;
  border: 2px solid rgb(96 165 250 / 18%);
  border-top-color: #60a5fa;
  border-radius: 50%;
  animation: assist-spin 0.9s linear infinite;
}

.assist-illustration {
  width: 72px;
  height: 64px;
  color: #60a5fa;
}

.assist-tabs {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
  padding: 4px;
  border: 1px solid var(--assist-border);
  border-radius: 10px;
  background: var(--assist-soft);
}

.assist-tabs button {
  height: 32px;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: var(--assist-muted);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
}

.assist-tabs button:hover {
  color: var(--assist-text);
}

.assist-tabs button.active {
  background: rgb(37 99 235 / 16%);
  color: #93c5fd;
  box-shadow: 0 2px 8px rgb(2 6 23 / 8%);
}

.assist-tab-panel {
  display: grid;
  gap: 9px;
}

.summary,
.question p,
.source,
.disclaimer,
.assist-empty-copy {
  margin: 0;
  white-space: pre-wrap;
}

.summary {
  padding: 13px;
  border: 1px solid var(--assist-border);
  border-radius: 11px;
  background: var(--assist-surface);
  color: var(--assist-text);
  font-size: 12px;
  line-height: 1.85;
}

.question {
  overflow: hidden;
  border: 1px solid var(--assist-border);
  border-radius: 10px;
  background: var(--assist-surface);
}

.question summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 11px 12px;
  font-size: 11px;
  font-weight: 600;
  line-height: 1.6;
  cursor: pointer;
  list-style: none;
}

.question summary::-webkit-details-marker {
  display: none;
}

.question-arrow {
  flex: 0 0 auto;
  color: var(--assist-muted);
  transition: transform 0.18s ease;
}

.question[open] .question-arrow {
  transform: rotate(180deg);
}

.question p {
  padding: 0 12px 10px;
  font-size: 11px;
  line-height: 1.8;
}

.question .source {
  padding-top: 8px;
  border-top: 1px solid var(--assist-border);
  color: var(--assist-muted);
  font-size: 10px;
}

.source-time {
  margin-left: 8px;
  padding: 2px 7px;
  border: 1px solid rgb(96 165 250 / 28%);
  border-radius: 999px;
  background: rgb(37 99 235 / 10%);
  color: #93c5fd;
  font-size: 10px;
  cursor: pointer;
}

.source-time:hover {
  background: rgb(37 99 235 / 18%);
  color: #bfdbfe;
}

.assist-empty-copy {
  color: var(--assist-muted);
  font-size: 11px;
}

.disclaimer {
  padding-top: 10px;
  border-top: 1px solid var(--assist-border);
  color: var(--assist-muted);
  font-size: 10px;
  line-height: 1.6;
}

.error {
  margin: 0;
  padding: 10px 12px;
  border: 1px solid rgb(248 113 113 / 24%);
  border-radius: 9px;
  background: rgb(239 68 68 / 8%);
  color: #fca5a5;
  font-size: 11px;
  line-height: 1.6;
}

@keyframes assist-spin {
  to { transform: rotate(360deg); }
}

@media (prefers-reduced-motion: reduce) {
  .loading-orbit {
    animation: none;
  }

  .question-arrow {
    transition: none;
  }
}
</style>
