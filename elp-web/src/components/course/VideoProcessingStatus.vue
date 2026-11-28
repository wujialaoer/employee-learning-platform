<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'

import { describeManagementError } from '@/api/management/courses'
import { getVideoStatus } from '@/api/media/status'
import type { CourseVideoItem } from '@/api/management/types'

const props = defineProps<{ courseId: string; videoId: string }>()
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
    <p v-else-if="video">状态：{{ video.status }}</p>
    <p v-if="video?.failureReason" class="error" role="alert">{{ video.failureReason }}</p>
    <p v-if="errorMessage" class="error" role="alert">{{ errorMessage }}</p>

    <dl v-if="video" class="metadata">
      <div><dt>文件名</dt><dd>{{ video.fileName }}</dd></div>
      <div><dt>大小</dt><dd>{{ video.sizeBytes }} 字节</dd></div>
      <div><dt>时长</dt><dd>{{ video.durationSec === null ? '—' : `${video.durationSec} 秒` }}</dd></div>
      <div><dt>宽高</dt><dd>{{ video.width && video.height ? `${video.width}×${video.height}` : '—' }}</dd></div>
    </dl>

    <button v-if="errorMessage || video?.status === 'FAILED'" type="button" @click="retry">重新查询</button>
  </section>
</template>

<style scoped>
.processing-status {
  display: grid;
  gap: 6px;
  margin-top: 8px;
  color: #6b7280;
  font-size: 13px;
}

.processing-status p {
  margin: 0;
}

.error {
  color: #b91c1c;
}

.metadata {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  margin: 0;
}

.metadata div {
  display: flex;
  gap: 4px;
}

.metadata dt {
  font-weight: 600;
}

.metadata dd {
  margin: 0;
}

button {
  justify-self: start;
  padding: 6px 10px;
  border: 1px solid #d1d5db;
  border-radius: 6px;
  background: #fff;
  cursor: pointer;
}
</style>
