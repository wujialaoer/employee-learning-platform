<script setup lang="ts">
import { computed } from 'vue'

import type { CourseVideoItem } from '@/api/management/types'
import type { PreviewChapter } from '@/api/management/preview'

const props = defineProps<{
  chapters: PreviewChapter[]
  videos: CourseVideoItem[]
  selectedVideoId: string
}>()

const emit = defineEmits<{
  select: [videoId: string]
}>()

const groups = computed(() =>
  props.chapters
    .filter((chapter) => chapter.enabled)
    .map((chapter) => ({
      chapter,
      videos: props.videos.filter((video) => video.chapterId === chapter.id && video.enabled),
    }))
    .filter((group) => group.videos.length > 0),
)

function duration(value: number | null): string {
  if (value === null) return '—'
  const minutes = Math.floor(value / 60)
  const seconds = value % 60
  return `${minutes}:${String(seconds).padStart(2, '0')}`
}
</script>

<template>
  <section class="directory" aria-labelledby="preview-directory-title">
    <h2 id="preview-directory-title">章节目录</h2>
    <p v-if="groups.length === 0" class="empty">暂无启用章节或视频。</p>
    <article v-for="group in groups" :key="group.chapter.id" class="chapter">
      <h3>{{ group.chapter.title }}</h3>
      <button
        v-for="video in group.videos"
        :key="video.id"
        type="button"
        class="video-item"
        :class="{ selected: video.id === selectedVideoId }"
        :aria-pressed="video.id === selectedVideoId ? 'true' : 'false'"
        @click="emit('select', video.id)"
      >
        <span>{{ video.title }}</span>
        <small>
          {{ video.status }} · {{ duration(video.durationSec) }}
          <template v-if="video.width && video.height"> · {{ video.width }}×{{ video.height }}</template>
        </small>
      </button>
    </article>
  </section>
</template>

<style scoped>
.directory h2 {
  margin: 0 0 14px;
  font-size: 18px;
}

.empty {
  color: #6b7280;
}

.chapter {
  margin-bottom: 16px;
}

.chapter h3 {
  margin: 0 0 8px;
  font-size: 15px;
}

.video-item {
  display: grid;
  width: 100%;
  gap: 4px;
  margin-top: 6px;
  padding: 10px 12px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  background: #fff;
  color: #1f2937;
  text-align: left;
  cursor: pointer;
}

.video-item:hover,
.video-item:focus-visible {
  border-color: #409eff;
  outline: 2px solid #409eff;
  outline-offset: 2px;
}

.video-item.selected {
  border-color: #409eff;
  background: #ecf5ff;
}

.video-item small {
  color: #6b7280;
}
</style>
