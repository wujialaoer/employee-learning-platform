<script setup lang="ts">
import type { CourseChapterDirectoryItem } from '@/api/courses/types'

defineProps<{
  chapters: CourseChapterDirectoryItem[]
  selectedVideoId: string
}>()
const emit = defineEmits<{ select: [videoId: string] }>()

const statusLabels = {
  NOT_STARTED: '未开始',
  IN_PROGRESS: '学习中',
  COMPLETED: '已完成',
} as const

const statusClasses = {
  NOT_STARTED: 'is-idle',
  IN_PROGRESS: 'is-active',
  COMPLETED: 'is-done',
} as const
</script>

<template>
  <!-- 设计稿 07 右栏：章节标题 + 视频行（学习状态 / 标题与上次位置 / 时长）；“章节目录”标题由侧栏 Tab 提供 -->
  <section class="ui-chap chapter-directory" aria-labelledby="learning-directory-title">
    <h2 id="learning-directory-title" class="sr-only">章节目录</h2>
    <p v-if="chapters.length === 0" class="ui-empty">暂无启用章节。</p>
    <template v-for="chapter in chapters" :key="chapter.id">
      <h4>{{ chapter.title }}</h4>
      <ul>
        <li v-for="video in chapter.videos" :key="video.id" :class="{ on: video.id === selectedVideoId }">
          <button
            type="button"
            class="video-row"
            :class="{ selected: video.id === selectedVideoId }"
            :aria-pressed="video.id === selectedVideoId ? 'true' : 'false'"
            @click="emit('select', video.id)"
          >
            <span class="st" :class="statusClasses[video.status]">{{ statusLabels[video.status] }}</span>
            <span class="tx">
              {{ video.title }}
              <small v-if="video.lastPositionSec > 0">上次位置：{{ Math.floor(video.lastPositionSec) }} 秒</small>
            </span>
            <span class="du">{{ Math.max(Math.round(video.durationSec / 60), 1) }} 分钟</span>
          </button>
        </li>
      </ul>
    </template>
  </section>
</template>
<style scoped>
.chapter-directory {
  min-width: 0;
  padding-bottom: 6px;
}

.chapter-directory ul {
  margin: 0;
  padding: 0;
  list-style: none;
}

.video-row {
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  padding: 9px 16px;
  border: 0;
  background: transparent;
  color: var(--elp-text-secondary);
  font: inherit;
  font-size: 13px;
  text-align: left;
  cursor: pointer;
}

.video-row:hover {
  background: var(--elp-surface-soft);
}

.video-row:focus-visible {
  outline: 2px solid var(--elp-primary);
  outline-offset: -2px;
}

.on .video-row {
  background: var(--elp-primary-soft);
  color: var(--elp-primary);
  font-weight: 500;
}

.st {
  flex: none;
  color: var(--elp-muted);
  font-size: 12px;
  font-weight: 400;
}

.st.is-done {
  color: var(--elp-success);
}

.st.is-active {
  color: var(--elp-primary);
}

.tx {
  display: grid;
  flex: 1;
  min-width: 0;
}

.tx small {
  margin-top: 3px;
  color: var(--elp-muted);
  font-size: 12px;
  font-weight: 400;
}

.du {
  flex: none;
  color: var(--elp-muted);
  font-size: 12px;
  font-weight: 400;
}
</style>
