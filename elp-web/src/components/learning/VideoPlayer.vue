<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import type { CourseVideoDirectoryItem } from '@/api/courses/types'

export interface PlaybackSample {
  videoId: string
  positionSec: number
  watchedDeltaSec: number
}

const props = defineProps<{
  courseId: string
  video: CourseVideoDirectoryItem | null
  initialPositionSec?: number
}>()
const emit = defineEmits<{
  sample: [sample: PlaybackSample]
  save: [reason: 'pause' | 'seek' | 'ended']
  ended: []
  playbackError: [message: string]
  playbackChange: [playing: boolean]
}>()

const videoElement = ref<HTMLVideoElement | null>(null)
const mediaError = ref('')
const lastPosition = ref(0)
let suppressPauseSave = false
const streamUrl = computed(() =>
  props.video
    ? `${import.meta.env.VITE_API_BASE_URL || '/api/v1'}/courses/${props.courseId}/videos/${props.video.id}/stream`
    : '',
)

function durationLimit(): number {
  const metadataDuration = videoElement.value?.duration
  const serverDuration = props.video?.durationSec
  const limits = [metadataDuration, serverDuration]
    .filter((value): value is number => typeof value === 'number' && Number.isFinite(value) && value > 0)
  return limits.length > 0 ? Math.min(...limits) : Number.POSITIVE_INFINITY
}

function clampPosition(value: number): number {
  const finite = Number.isFinite(value) ? value : 0
  return Math.min(Math.max(finite, 0), durationLimit())
}

function currentPosition(): number {
  const value = videoElement.value?.currentTime
  return clampPosition(typeof value === 'number' ? value : 0)
}

function reportPosition(delta?: number): void {
  if (!props.video) return
  const position = currentPosition()
  const requestedDelta = delta ?? Math.max(position - lastPosition.value, 0)
  const watchedDeltaSec = Number.isFinite(requestedDelta)
    ? Math.max(requestedDelta, 0)
    : 0
  lastPosition.value = position
  emit('sample', { videoId: props.video.id, positionSec: position, watchedDeltaSec })
}

function restorePosition(): void {
  const element = videoElement.value
  if (!element) return
  const position = clampPosition(props.initialPositionSec ?? 0)
  if (position > 0 && Number.isFinite(element.duration) && position <= element.duration) {
    element.currentTime = position
  }
  lastPosition.value = currentPosition()
}

function onTimeUpdate(): void {
  reportPosition()
}

function onPause(): void {
  reportPosition()
  emit('playbackChange', false)
  if (suppressPauseSave) {
    suppressPauseSave = false
    return
  }
  emit('save', 'pause')
}

function onPlay(): void {
  emit('playbackChange', true)
}

function onSeeking(): void {
  reportPosition(0)
  emit('save', 'seek')
}

function onEnded(): void {
  reportPosition()
  emit('save', 'ended')
  emit('ended')
}

function onError(): void {
  mediaError.value = '视频加载失败，请检查课程访问权限、网络连接或视频处理状态。'
  emit('playbackError', mediaError.value)
}

async function togglePlayback(): Promise<void> {
  const element = videoElement.value
  if (!element) return
  if (element.paused) {
    try {
      await element.play()
    } catch {
      onError()
    }
  } else element.pause()
}

function seekBy(seconds: number): void {
  const element = videoElement.value
  if (!element) return
  element.currentTime = clampPosition(element.currentTime + seconds)
}

function toggleMute(): void {
  if (videoElement.value) videoElement.value.muted = !videoElement.value.muted
}

async function toggleFullscreen(): Promise<void> {
  if (videoElement.value?.requestFullscreen) await videoElement.value.requestFullscreen()
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === ' ' || event.key.toLowerCase() === 'k') {
    event.preventDefault()
    void togglePlayback()
  } else if (event.key === 'ArrowLeft') {
    event.preventDefault()
    seekBy(-5)
  } else if (event.key === 'ArrowRight') {
    event.preventDefault()
    seekBy(5)
  } else if (event.key.toLowerCase() === 'm') {
    toggleMute()
  } else if (event.key.toLowerCase() === 'f') {
    event.preventDefault()
    void toggleFullscreen()
  }
}

function pauseForSwitch(): void {
  const element = videoElement.value
  if (!element) return
  suppressPauseSave = !element.paused
  reportPosition()
  if (!element.paused) element.pause()
  else suppressPauseSave = false
}

defineExpose({ pauseForSwitch })

watch(
  () => [props.video?.id, props.initialPositionSec],
  () => {
    mediaError.value = ''
    lastPosition.value = 0
    suppressPauseSave = false
  },
)
onMounted(() => {
  mediaError.value = ''
})
onBeforeUnmount(() => {
  reportPosition()
})
</script>

<template>
  <section class="learning-player" :aria-label="`视频播放器：${video?.title ?? '未选择视频'}`">
    <div v-if="!video" class="state">请选择章节中的视频。</div>
    <template v-else>
      <video
        ref="videoElement"
        :key="video.id"
        :src="streamUrl"
        controls
        preload="metadata"
        tabindex="0"
        :aria-label="`学习视频：${video.title}`"
        @loadedmetadata="restorePosition"
        @play="onPlay"
        @timeupdate="onTimeUpdate"
        @pause="onPause"
        @seeking="onSeeking"
        @ended="onEnded"
        @error="onError"
        @keydown="onKeydown"
      />
      <p v-if="mediaError" class="error" role="alert">{{ mediaError }}</p>
      <p class="help">键盘：空格/K 播放或暂停，左右方向键快退/快进 5 秒，M 静音，F 全屏。</p>
    </template>
  </section>
</template>

<style scoped>
.learning-player {
  display: grid;
  min-width: 0;
  gap: 10px;
}
.learning-player video {
  width: 100%;
  min-height: 320px;
  border-radius: 8px;
  background: #111827;
}
.learning-player video:focus-visible {
  outline: 3px solid var(--elp-primary, #2563eb);
  outline-offset: 3px;
}
.state,
.help,
.error {
  margin: 0;
}
.state,
.help {
  color: #6b7280;
  font-size: 13px;
}
.error {
  color: #b91c1c;
}
</style>
