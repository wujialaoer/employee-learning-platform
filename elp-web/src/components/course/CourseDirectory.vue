<script setup lang="ts">
import type { CourseChapterDirectoryItem } from '@/api/courses/types'

const props = defineProps<{
  chapters: CourseChapterDirectoryItem[]
  selectedVideoId: string
}>()
const emit = defineEmits<{ select: [videoId: string] }>()

const statusLabels = {
  NOT_STARTED: '未开始',
  IN_PROGRESS: '学习中',
  COMPLETED: '已完成',
} as const
</script>

<template>
  <section class="directory" aria-labelledby="course-directory-title">
    <h2 id="course-directory-title">章节目录</h2>
    <p v-if="chapters.length === 0" class="empty">暂无启用章节。</p>
    <article v-for="chapter in chapters" :key="chapter.id" class="chapter">
      <h3>{{ chapter.title }}</h3>
      <button
        v-for="video in chapter.videos"
        :key="video.id"
        type="button"
        class="video-row"
        :class="{ selected: video.id === selectedVideoId }"
        :aria-pressed="video.id === selectedVideoId ? 'true' : 'false'"
        @click="emit('select', video.id)"
      >
        <span>{{ video.title }}</span>
        <small>{{ statusLabels[video.status] }} · {{ Math.round(video.durationSec / 60) }} 分钟</small>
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

.video-row {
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

.video-row:hover,
.video-row:focus-visible,
.video-row.selected {
  border-color: var(--elp-primary, #2563eb);
  outline: 2px solid var(--elp-primary, #2563eb);
  outline-offset: 2px;
}

.video-row.selected {
  background: #ecf5ff;
}

.video-row small {
  color: #6b7280;
}
</style>
