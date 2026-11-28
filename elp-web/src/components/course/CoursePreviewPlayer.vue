<script setup lang="ts">
import { ref, watch } from 'vue'

import { previewStreamUrl } from '@/api/management/preview'
import type { CourseVideoItem } from '@/api/management/types'

const props = defineProps<{
  courseId: string
  video: CourseVideoItem | null
}>()

const streamError = ref(false)

watch(
  () => [props.video?.id, props.video?.status],
  () => {
    streamError.value = false
  },
)
</script>

<template>
  <section class="player" aria-labelledby="preview-player-title">
    <h2 id="preview-player-title">视频预览</h2>
    <p v-if="!video" class="player-state">请选择目录中的视频。</p>
    <p v-else-if="!video.enabled" class="player-state">该视频已停用，不能预览。</p>
    <p v-else-if="video.status !== 'READY'" class="player-state">
      视频当前状态为 {{ video.status }}，暂时不能播放。
      <span v-if="video.failureReason">失败原因：{{ video.failureReason }}</span>
    </p>
    <p v-else-if="streamError" class="player-state" role="alert">预览视频加载失败，请稍后重试。</p>
    <video
      v-else-if="video.status === 'READY'"
      class="video"
      controls
      preload="metadata"
      :src="previewStreamUrl(courseId, video.id)"
      :aria-label="`预览视频：${video.title}`"
      @error="streamError = true"
    >
      当前浏览器不支持视频播放。
    </video>
  </section>
</template>

<style scoped>
.player h2 {
  margin: 0 0 14px;
  font-size: 18px;
}

.player-state {
  display: grid;
  min-height: 180px;
  place-items: center;
  border: 1px dashed #d1d5db;
  border-radius: 8px;
  color: #6b7280;
  text-align: center;
}

.video {
  width: 100%;
  max-height: 520px;
  border-radius: 8px;
  background: #000;
}
</style>
