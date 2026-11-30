<script setup lang="ts">
import { ref, watch } from 'vue'

import type { MyLearningItem } from '@/api/learning/types'

const props = defineProps<{ item: MyLearningItem }>()
const emit = defineEmits<{
  action: [courseId: string]
  detail: [courseId: string]
}>()

const coverFailed = ref(false)
watch(
  () => props.item.cover.url,
  () => {
    coverFailed.value = false
  },
)

function formatTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date)
}
</script>

<template>
  <article class="learning-card">
    <button
      type="button"
      class="cover"
      :aria-label="`查看《${item.courseTitle}》课程详情（${item.status === 'COMPLETED' ? '已完成' : '学习中'}${item.sensitivity === 'SENSITIVE' ? '，敏感课程' : ''}）`"
      @click="emit('detail', item.courseId)"
    >
      <img v-if="item.cover.url && !coverFailed" :src="item.cover.url" alt="" @error="coverFailed = true" />
      <span v-else class="cover-placeholder">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H11v16H6.5A2.5 2.5 0 0 0 4 21.5v-16Z" />
          <path d="M20 5.5A2.5 2.5 0 0 0 17.5 3H13v16h4.5a2.5 2.5 0 0 1 2.5 2.5v-16Z" />
        </svg>
        暂无封面
      </span>
      <span class="status-badge" :class="item.status === 'COMPLETED' ? 'done' : 'doing'">
        {{ item.status === 'COMPLETED' ? '已完成' : '学习中' }}
      </span>
      <span v-if="item.sensitivity === 'SENSITIVE'" class="sensitivity-badge">敏感</span>
      <span class="cover-overlay" aria-hidden="true">
        <span>{{ item.status === 'COMPLETED' ? '复习课程' : '继续学习' }}</span>
      </span>
    </button>

    <div class="copy">
      <h2 :title="item.courseTitle">{{ item.courseTitle }}</h2>
      <p class="course-meta">
        <span>{{ item.category.name }}</span>
        <span class="meta-dot" aria-hidden="true">·</span>
        <span>{{ item.lecturer.displayName }}</span>
      </p>

      <div class="learning-count">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="12" r="9" />
          <path d="m8 12 2.5 2.5L16 9" />
        </svg>
        <span>已完成视频 {{ item.completedVideoCount }} / 有效视频 {{ item.totalVideoCount }}</span>
      </div>

      <p class="recent-time">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="12" r="9" />
          <path d="M12 7v5l3 2" />
        </svg>
        <span>最近学习：</span>
        <time :datetime="item.lastLearnedAt">{{ formatTime(item.lastLearnedAt) }}</time>
      </p>

      <div class="actions">
        <el-button type="primary" size="small" @click="emit('action', item.courseId)">
          {{ item.action === 'REVIEW' ? '复习课程' : '继续学习' }}
        </el-button>
        <el-button size="small" @click="emit('detail', item.courseId)">查看详情</el-button>
      </div>
    </div>
  </article>
</template>

<style scoped>
.learning-card {
  display: flex;
  min-width: 0;
  height: 100%;
  flex-direction: column;
  overflow: hidden;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: var(--elp-radius, 16px);
  background: var(--elp-surface, #fff);
  box-shadow: 0 2px 8px color-mix(in srgb, var(--elp-navy, #101d3f) 4%, transparent);
  transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
}

.learning-card:hover,
.learning-card:focus-within {
  border-color: color-mix(in srgb, var(--elp-primary, #2563eb) 35%, var(--elp-border, #e5eaf2));
  box-shadow: var(--elp-shadow, 0 12px 32px rgba(15, 23, 42, 0.08));
  transform: translateY(-3px);
}

.cover {
  position: relative;
  display: grid;
  width: 100%;
  aspect-ratio: 16 / 10;
  flex-shrink: 0;
  place-items: center;
  overflow: hidden;
  padding: 0;
  border: 0;
  border-radius: 0;
  background: var(--elp-bg, #f5f7fb);
  color: var(--elp-muted, #64748b);
  cursor: pointer;
}

.cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform 0.3s ease;
}

.learning-card:hover .cover img {
  transform: scale(1.025);
}

.cover-placeholder {
  display: grid;
  place-items: center;
  gap: 7px;
  font-size: 12px;
}

.cover-placeholder svg {
  width: 32px;
  height: 32px;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.5;
  opacity: 0.65;
}

.status-badge,
.sensitivity-badge {
  position: absolute;
  top: 11px;
  z-index: 2;
  padding: 5px 9px;
  border: 1px solid color-mix(in srgb, var(--elp-surface, #fff) 55%, transparent);
  border-radius: 999px;
  color: var(--elp-surface, #fff);
  font-size: 11px;
  font-weight: 600;
  line-height: 1;
  box-shadow: 0 4px 12px color-mix(in srgb, var(--elp-navy, #101d3f) 14%, transparent);
}

.status-badge {
  left: 11px;
}

.status-badge.doing {
  background: var(--elp-primary, #2563eb);
}

.status-badge.done {
  background: var(--elp-navy, #101d3f);
}

.sensitivity-badge {
  right: 11px;
  background: var(--elp-primary-dark, #1d4ed8);
}

.cover-overlay {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  background: color-mix(in srgb, var(--elp-navy, #101d3f) 48%, transparent);
  color: var(--elp-surface, #fff);
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 1px;
  opacity: 0;
  transition: opacity 0.2s ease;
}

.learning-card:hover .cover-overlay,
.learning-card:focus-within .cover-overlay {
  opacity: 1;
}

.copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  padding: 15px;
}

.copy h2 {
  display: -webkit-box;
  min-height: 46px;
  margin: 0;
  overflow: hidden;
  color: var(--elp-text, #172033);
  font-size: 16px;
  line-height: 1.45;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.course-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 7px 0 0;
  overflow: hidden;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
  white-space: nowrap;
}

.course-meta span {
  overflow: hidden;
  text-overflow: ellipsis;
}

.meta-dot {
  flex-shrink: 0;
}

.learning-count {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-top: 12px;
  padding: 9px 10px;
  border-radius: 10px;
  background: color-mix(in srgb, var(--elp-primary, #2563eb) 7%, var(--elp-surface, #fff));
  color: var(--elp-primary-dark, #1d4ed8);
  font-size: 12px;
  line-height: 1.45;
}

.learning-count svg,
.recent-time svg {
  width: 15px;
  height: 15px;
  flex-shrink: 0;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.7;
}

.recent-time {
  display: flex;
  align-items: center;
  gap: 5px;
  margin: 11px 0 0;
  color: var(--elp-muted, #64748b);
  font-size: 11px;
  line-height: 1.5;
}

.recent-time time {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: auto;
  padding-top: 15px;
}

.cover:focus-visible,
.actions :deep(.el-button:focus-visible) {
  outline: 3px solid color-mix(in srgb, var(--elp-primary, #2563eb) 45%, transparent);
  outline-offset: 2px;
}

.cover:focus-visible {
  outline-offset: -4px;
}

@media (prefers-reduced-motion: reduce) {
  .learning-card,
  .cover img,
  .cover-overlay {
    transition: none;
  }

  .learning-card:hover,
  .learning-card:focus-within,
  .learning-card:hover .cover img {
    transform: none;
  }
}
</style>
