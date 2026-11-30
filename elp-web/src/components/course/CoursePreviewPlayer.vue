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
.player {
  display: grid;
  gap: 14px;
  min-width: 0;
}

.player h2 {
  margin: 0;
  color: var(--elp-navy, #101d3f);
  font-size: 17px;
}

.player-state {
  display: grid;
  min-height: 260px;
  place-items: center;
  padding: 24px;
  border: 1px dashed #334155;
  border-radius: 14px;
  background: #0f172a;
  color: #94a3b8;
  font-size: 13px;
  line-height: 1.7;
  text-align: center;
}

.player-state span {
  display: block;
  margin-top: 6px;
  color: #cbd5e1;
}

.video {
  width: 100%;
  min-height: 320px;
  max-height: 560px;
  border-radius: 14px;
  background: #000;
  box-shadow: 0 18px 36px rgb(2 6 23 / 22%);
}

.video:focus-visible {
  outline: 3px solid #60a5fa;
  outline-offset: 3px;
}

@media (max-width: 640px) {
  .video {
    min-height: 220px;
  }
}
</style>
