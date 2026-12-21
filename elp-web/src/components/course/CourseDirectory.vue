<script setup lang="ts">
import type { CourseChapterDirectoryItem } from '@/api/courses/types'

// heading=false 时由外层卡片头提供“章节目录”标题，组件只渲染章节与视频行。
withDefaults(defineProps<{
  chapters: CourseChapterDirectoryItem[]
  selectedVideoId: string
  heading?: boolean
}>(), { heading: true })
const emit = defineEmits<{ select: [videoId: string] }>()

const statusLabels = {
  NOT_STARTED: '未开始',
  IN_PROGRESS: '学习中',
  COMPLETED: '已完成',
} as const
</script>

<template>
  <section
    class="ui-chap directory"
    :aria-labelledby="heading ? 'course-directory-title' : undefined"
    :aria-label="heading ? undefined : '章节目录'"
  >
    <h2 v-if="heading" id="course-directory-title">章节目录</h2>
    <p v-if="chapters.length === 0" class="ui-empty">暂无启用章节。</p>
    <article v-for="chapter in chapters" :key="chapter.id" class="chapter">
      <h3>{{ chapter.title }}</h3>
      <ul>
        <li
          v-for="video in chapter.videos"
          :key="video.id"
          :class="{ on: video.id === selectedVideoId }"
        >
          <button
            type="button"
            class="video-row tx"
            :class="{ selected: video.id === selectedVideoId }"
            :aria-pressed="video.id === selectedVideoId ? 'true' : 'false'"
            @click="emit('select', video.id)"
          >
            <span class="st" :class="video.status.toLowerCase()">{{ statusLabels[video.status] }}</span>
            <span class="vt">{{ video.title }}</span>
            <span class="du">{{ Math.round(video.durationSec / 60) }} 分钟</span>
          </button>
        </li>
      </ul>
    </article>
  </section>
</template>

<style scoped>
/* 设计稿 06 / 07：章节目录 = 章标题 + 视频行（状态 · 标题 · 时长） */
.directory h2 {
  margin: 0 0 6px;
  color: var(--elp-heading);
  font-size: 15px;
  font-weight: 600;
}

.chapter h3 {
  margin: 0;
  padding: 12px 16px 6px;
  color: var(--elp-text-secondary);
  font-size: 13px;
  font-weight: 600;
}

.chapter ul {
  margin: 0;
  padding: 0;
  list-style: none;
}

.chapter li {
  color: var(--elp-text-secondary);
  font-size: 13px;
}

.chapter li.on {
  background: var(--elp-primary-soft);
  color: var(--elp-primary);
  font-weight: 500;
}

.st {
  flex: none;
  width: 44px;
  font-size: 12px;
}

.st.completed {
  color: var(--elp-success);
}

.st.not_started,
.st.in_progress {
  color: var(--elp-muted);
}

.chapter li.on .st.in_progress {
  color: var(--elp-primary);
}

.video-row {
  display: flex;
  width: 100%;
  min-width: 0;
  align-items: center;
  gap: 10px;
  padding: 9px 16px;
  border: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.video-row:focus-visible {
  outline-offset: -2px;
}

.vt {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.du {
  flex: none;
  margin-left: auto;
  color: var(--elp-muted);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}
</style>
