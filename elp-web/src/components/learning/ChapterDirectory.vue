<script setup lang="ts">
import type { CourseChapterDirectoryItem } from '@/api/courses/types'

const props = defineProps<{
  chapters: CourseChapterDirectoryItem[]
  selectedVideoId: string
  variant?: 'light' | 'dark'
}>()
const emit = defineEmits<{ select: [videoId: string] }>()

const statusLabels = {
  NOT_STARTED: '未开始',
  IN_PROGRESS: '学习中',
  COMPLETED: '已完成',
} as const
</script>

<template>
  <section
    class="chapter-directory"
    :class="{ 'chapter-directory--dark': variant === 'dark' }"
    aria-labelledby="learning-directory-title"
  >
    <div class="directory-heading">
      <h2 id="learning-directory-title">章节目录</h2>
      <span>{{ chapters.length }} 章</span>
    </div>
    <p v-if="chapters.length === 0" class="empty">暂无启用章节。</p>
    <article v-for="(chapter, chapterIndex) in chapters" :key="chapter.id" class="chapter">
      <header class="chapter-heading">
        <span class="chapter-number" aria-hidden="true">{{ String(chapterIndex + 1).padStart(2, '0') }}</span>
        <h3>{{ chapter.title }}</h3>
        <span class="chapter-count">{{ chapter.videos.length }} 节</span>
      </header>
      <button
        v-for="video in chapter.videos"
        :key="video.id"
        type="button"
        class="video-row"
        :class="{ selected: video.id === props.selectedVideoId }"
        :aria-pressed="video.id === props.selectedVideoId ? 'true' : 'false'"
        @click="emit('select', video.id)"
      >
        <span class="play-mark" aria-hidden="true">▶</span>
        <span class="video-copy">
          <span class="video-title">{{ video.title }}</span>
          <small>{{ statusLabels[video.status] }} · {{ Math.max(Math.round(video.durationSec / 60), 1) }} 分钟</small>
          <small v-if="video.lastPositionSec > 0">上次位置：{{ Math.floor(video.lastPositionSec) }} 秒</small>
        </span>
        <span class="status-dot" :class="`status-dot--${video.status.toLowerCase()}`" aria-hidden="true"></span>
      </button>
    </article>
  </section>
</template>

<style scoped>
.chapter-directory {
  --directory-text: #172033;
  --directory-muted: #64748b;
  --directory-border: #e5eaf2;
  --directory-surface: #fff;
  --directory-hover: #f8fafc;
  --directory-selected: #eff6ff;
  display: grid;
  gap: 14px;
  color: var(--directory-text);
}

.chapter-directory--dark {
  --directory-text: #e2e8f0;
  --directory-muted: #94a3b8;
  --directory-border: rgb(148 163 184 / 14%);
  --directory-surface: rgb(255 255 255 / 3%);
  --directory-hover: rgb(255 255 255 / 6%);
  --directory-selected: rgb(37 99 235 / 20%);
}

.directory-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.directory-heading h2 {
  margin: 0;
  font-size: 15px;
}

.directory-heading > span {
  color: var(--directory-muted);
  font-size: 11px;
}

.empty {
  margin: 0;
  color: var(--directory-muted);
  font-size: 13px;
}

.chapter {
  display: grid;
  gap: 7px;
}

.chapter-heading {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 2px;
}

.chapter-number {
  color: #60a5fa;
  font-size: 10px;
  font-weight: 750;
  letter-spacing: 0.08em;
}

.chapter-heading h3 {
  min-width: 0;
  margin: 0;
  overflow: hidden;
  font-size: 12px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chapter-count {
  margin-left: auto;
  color: var(--directory-muted);
  font-size: 10px;
}

.video-row {
  display: grid;
  grid-template-columns: 22px minmax(0, 1fr) 7px;
  gap: 9px;
  align-items: center;
  width: 100%;
  padding: 11px 10px;
  border: 1px solid var(--directory-border);
  border-radius: 10px;
  background: var(--directory-surface);
  color: var(--directory-text);
  text-align: left;
  cursor: pointer;
  transition: border-color 0.18s ease, background-color 0.18s ease, transform 0.18s ease;
}

.video-row:hover {
  border-color: rgb(96 165 250 / 45%);
  background: var(--directory-hover);
  transform: translateX(2px);
}

.video-row:focus-visible {
  outline: 2px solid #60a5fa;
  outline-offset: 2px;
}

.video-row.selected {
  border-color: rgb(96 165 250 / 48%);
  background: var(--directory-selected);
  box-shadow: inset 3px 0 0 #3b82f6;
}

.play-mark {
  display: grid;
  width: 22px;
  height: 22px;
  place-items: center;
  border-radius: 7px;
  background: rgb(96 165 250 / 10%);
  color: #60a5fa;
  font-size: 8px;
}

.video-row.selected .play-mark {
  background: #2563eb;
  color: #fff;
}

.video-copy {
  display: grid;
  min-width: 0;
  gap: 4px;
}

.video-title {
  overflow: hidden;
  font-size: 12px;
  font-weight: 550;
  line-height: 1.5;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.video-copy small {
  color: var(--directory-muted);
  font-size: 10px;
  line-height: 1.4;
}

.status-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #64748b;
}

.status-dot--in_progress {
  background: #3b82f6;
  box-shadow: 0 0 0 3px rgb(59 130 246 / 12%);
}

.status-dot--completed {
  background: #10b981;
}

@media (prefers-reduced-motion: reduce) {
  .video-row {
    transition: none;
  }

  .video-row:hover {
    transform: none;
  }
}
</style>
