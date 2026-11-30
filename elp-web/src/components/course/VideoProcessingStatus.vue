<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'

import { describeManagementError } from '@/api/management/courses'
import { getVideoStatus } from '@/api/media/status'
import type { CourseVideoItem } from '@/api/management/types'

const props = defineProps<{ courseId: string; videoId: string }>()
const statusLabels: Record<string, string> = {
  UPLOADING: '上传中',
  PROCESSING: '处理中',
  READY: '已就绪',
  FAILED: '处理失败',
}
const video = ref<CourseVideoItem | null>(null)
const loading = ref(false)
const errorMessage = ref('')
const attempt = ref(0)
let timer: ReturnType<typeof setTimeout> | null = null
let stopped = false

function clearTimer(): void {
  if (timer !== null) clearTimeout(timer)
  timer = null
}

async function poll(): Promise<void> {
  if (stopped || loading.value) return
  loading.value = true
  errorMessage.value = ''
  try {
    video.value = await getVideoStatus(props.courseId, props.videoId)
    if (video.value.status === 'READY' || video.value.status === 'FAILED') {
      stopped = true
      clearTimer()
      return
    }
    attempt.value += 1
    const delay = Math.min(2000 * 2 ** Math.max(attempt.value - 1, 0), 30000)
    timer = setTimeout(() => void poll(), delay)
  } catch (error) {
    errorMessage.value = describeManagementError(error).message
    attempt.value += 1
    const delay = Math.min(2000 * 2 ** Math.max(attempt.value - 1, 0), 30000)
    timer = setTimeout(() => void poll(), delay)
  } finally {
    loading.value = false
  }
}

function retry(): void {
  stopped = false
  attempt.value = 0
  clearTimer()
  void poll()
}

onMounted(() => void poll())
onBeforeUnmount(() => {
  stopped = true
  clearTimer()
})
</script>

<template>
  <section class="processing-status" aria-live="polite">
    <p v-if="loading && !video">正在读取视频处理状态……</p>
    <p v-else-if="video">
      状态：<span class="status-pill" :class="`status-pill--${video.status.toLowerCase()}`">{{ statusLabels[video.status] ?? video.status }}<span class="sr-only">{{ video.status }}</span></span>
    </p>
    <p v-if="video?.failureReason" class="error" role="alert">{{ video.failureReason }}</p>
    <p v-if="errorMessage" class="error" role="alert">{{ errorMessage }}</p>

    <dl v-if="video" class="metadata">
      <div><dt>文件名</dt><dd>{{ video.fileName }}</dd></div>
      <div><dt>大小</dt><dd>{{ video.sizeBytes }} 字节</dd></div>
      <div><dt>时长</dt><dd>{{ video.durationSec === null ? '—' : `${video.durationSec} 秒` }}</dd></div>
      <div><dt>宽高</dt><dd>{{ video.width && video.height ? `${video.width}×${video.height}` : '—' }}</dd></div>
    </dl>

    <button v-if="errorMessage || video?.status === 'FAILED'" class="retry" type="button" @click="retry">重新查询</button>
  </section>
</template>

<style scoped>
.processing-status {
  display: grid;
  gap: 7px;
  min-width: 0;
  color: var(--elp-muted, #64748b);
  font-size: 11px;
}

.processing-status p {
  margin: 0;
  line-height: 1.6;
}

.error {
  padding: 7px 9px;
  border-radius: 8px;
  background: #fef2f2;
  color: #b91c1c;
}

.metadata {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px 12px;
  margin: 0;
}

.metadata div {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.metadata dt {
  color: #94a3b8;
  font-size: 10px;
}

.metadata dd {
  margin: 0;
  overflow: hidden;
  color: #475569;
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.status-pill {
  display: inline-flex;
  align-items: center;
  padding: 3px 8px;
  border-radius: 999px;
  background: #f1f5f9;
  color: #475569;
  font-size: 10px;
  font-weight: 650;
}

.status-pill--processing {
  background: #fef3c7;
  color: #92400e;
}

.status-pill--ready {
  background: #dcfce7;
  color: #166534;
}

.status-pill--failed {
  background: #fee2e2;
  color: #991b1b;
}

.retry {
  justify-self: start;
  padding: 6px 10px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 8px;
  background: var(--elp-surface, #fff);
  color: var(--elp-primary-dark, #1d4ed8);
  font-size: 11px;
  cursor: pointer;
}

.retry:hover {
  border-color: #93c5fd;
  background: var(--elp-primary-soft, #eff6ff);
}

.retry:focus-visible {
  outline: 3px solid rgb(37 99 235 / 20%);
  outline-offset: 2px;
}
</style>
