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
    <article v-for="(group, index) in groups" :key="group.chapter.id" class="chapter">
      <h3><span aria-hidden="true">{{ String(index + 1).padStart(2, '0') }}</span>{{ group.chapter.title }}</h3>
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
  color: var(--elp-navy, #101d3f);
  font-size: 17px;
}

.empty {
  padding: 24px 16px;
  border: 1px dashed var(--elp-border, #e5eaf2);
  border-radius: 12px;
  background: var(--elp-surface-soft, #f8fafc);
  color: var(--elp-muted, #64748b);
  font-size: 13px;
  text-align: center;
}

.chapter {
  margin-bottom: 18px;
}

.chapter h3 {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0 0 8px;
  color: var(--elp-text, #172033);
  font-size: 13px;
}

.chapter h3 span {
  color: var(--elp-primary, #2563eb);
  font-size: 10px;
  letter-spacing: 0.08em;
}

.video-item {
  display: grid;
  width: 100%;
  gap: 5px;
  margin-top: 7px;
  padding: 11px 12px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 10px;
  background: var(--elp-surface, #fff);
  color: var(--elp-text, #172033);
  text-align: left;
  cursor: pointer;
  transition: border-color 0.18s ease, background-color 0.18s ease, transform 0.18s ease;
}

.video-item:hover {
  border-color: #93c5fd;
  background: #f8fbff;
  transform: translateX(2px);
}

.video-item:focus-visible {
  border-color: var(--elp-primary, #2563eb);
  outline: 3px solid rgb(37 99 235 / 22%);
  outline-offset: 2px;
}

.video-item.selected {
  border-color: #60a5fa;
  background: var(--elp-primary-soft, #eff6ff);
  box-shadow: inset 3px 0 0 var(--elp-primary, #2563eb);
}

.video-item small {
  color: var(--elp-muted, #64748b);
  font-size: 11px;
  line-height: 1.5;
}

@media (prefers-reduced-motion: reduce) {
  .video-item {
    transition: none;
  }

  .video-item:hover {
    transform: none;
  }
}
</style>
