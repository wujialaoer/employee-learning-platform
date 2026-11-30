<script setup lang="ts">
import { ref, watch } from 'vue'

import type { CourseCatalogItem, LearningAction } from '@/api/courses/types'

const props = defineProps<{ course: CourseCatalogItem }>()
const emit = defineEmits<{
  action: [courseId: string, action: LearningAction]
  detail: [courseId: string]
}>()

const coverFailed = ref(false)
watch(
  () => props.course.cover.url,
  () => {
    coverFailed.value = false
  },
)

const actionLabels: Record<LearningAction, string> = {
  START: '开始学习',
  CONTINUE: '继续学习',
  REVIEW: '复习课程',
}

function formatDuration(seconds: number): string {
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return `${minutes} 分钟`
  return `${Math.floor(minutes / 60)} 小时 ${minutes % 60} 分钟`
}
</script>

<template>
  <article class="course-card">
    <button
      type="button"
      class="cover"
      :aria-label="`查看《${course.title}》课程详情${course.sensitivity === 'SENSITIVE' ? '（敏感课程）' : ''}`"
      @click="emit('detail', course.id)"
    >
      <img v-if="course.cover.url && !coverFailed" :src="course.cover.url" alt="" @error="coverFailed = true" />
      <span v-else class="cover-placeholder">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H11v16H6.5A2.5 2.5 0 0 0 4 21.5v-16Z" />
          <path d="M20 5.5A2.5 2.5 0 0 0 17.5 3H13v16h4.5a2.5 2.5 0 0 1 2.5 2.5v-16Z" />
        </svg>
        暂无封面
      </span>
      <span class="cover-badges" aria-hidden="true">
        <span class="cover-badge">课程</span>
        <span v-if="course.sensitivity === 'SENSITIVE'" class="cover-badge sensitive">敏感</span>
      </span>
      <span class="cover-overlay" aria-hidden="true">
        <span>查看课程</span>
      </span>
    </button>

    <div class="course-copy">
      <div class="title-row">
        <h2 :title="course.title">{{ course.title }}</h2>
      </div>
      <p class="course-meta">
        <span>{{ course.category.name }}</span>
        <span class="meta-dot" aria-hidden="true">·</span>
        <span>{{ course.lecturer.displayName }}</span>
      </p>
      <p class="summary">{{ course.summary }}</p>

      <div class="rating-row">
        <template v-if="course.averageRating !== null">
          <span class="rating-stars" aria-hidden="true">
            <svg
              v-for="star in 10"
              :key="star"
              viewBox="0 0 20 20"
              :class="{ filled: star <= Math.round(course.averageRating) }"
            >
              <path d="m10 1.8 2.47 5.01 5.53.8-4 3.9.94 5.5L10 14.36l-4.94 2.65.94-5.5-4-3.9 5.53-.8L10 1.8Z" />
            </svg>
          </span>
          <strong class="rating-value">{{ course.averageRating }}</strong>
          <span class="rating-unit">分</span>
          <span class="rating-count">{{ course.ratingCount }} 人评分</span>
        </template>
        <span v-else class="no-rating">暂无评分</span>
      </div>

      <div class="course-facts">
        <span>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M16 20v-1.5a4.5 4.5 0 0 0-4.5-4.5h-3A4.5 4.5 0 0 0 4 18.5V20" />
            <circle cx="10" cy="7" r="4" />
            <path d="M17 11a3 3 0 0 0 0-6M20 20v-1.5a4.5 4.5 0 0 0-3-4.24" />
          </svg>
          {{ course.learnerCount }} 人学习
        </span>
        <span>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <rect x="3" y="5" width="13" height="14" rx="2" />
            <path d="m16 10 5-3v10l-5-3" />
          </svg>
          {{ course.videoCount }} 个视频
        </span>
        <span>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="12" r="9" />
            <path d="M12 7v5l3 2" />
          </svg>
          {{ formatDuration(course.totalDurationSec) }}
        </span>
      </div>

      <div class="learning-count">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="12" cy="12" r="9" />
          <path d="m8 12 2.5 2.5L16 9" />
        </svg>
        <span>已完成视频 {{ course.learning.completedVideoCount }} / 有效视频 {{ course.learning.totalVideoCount }}</span>
      </div>

      <div class="actions">
        <el-button type="primary" size="small" @click="emit('action', course.id, course.learning.action)">
          {{ actionLabels[course.learning.action] }}
        </el-button>
        <el-button size="small" @click="emit('detail', course.id)">查看详情</el-button>
      </div>
    </div>
  </article>
</template>

<style scoped>
.course-card {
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

.course-card:hover,
.course-card:focus-within {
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

.course-card:hover .cover img {
  transform: scale(1.025);
}

.cover-placeholder {
  display: grid;
  place-items: center;
  gap: 8px;
  font-size: 13px;
}

.cover-placeholder svg {
  width: 36px;
  height: 36px;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.5;
  opacity: 0.65;
}

.cover-badges {
  position: absolute;
  top: 12px;
  left: 12px;
  z-index: 2;
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.cover-badge {
  padding: 4px 9px;
  border: 1px solid color-mix(in srgb, var(--elp-surface, #fff) 55%, transparent);
  border-radius: 999px;
  background: var(--elp-primary, #2563eb);
  color: var(--elp-surface, #fff);
  font-size: 11px;
  font-weight: 600;
  line-height: 1;
  box-shadow: 0 4px 12px color-mix(in srgb, var(--elp-navy, #101d3f) 14%, transparent);
}

.cover-badge.sensitive {
  background: var(--elp-navy, #101d3f);
}

.cover-overlay {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  background: color-mix(in srgb, var(--elp-navy, #101d3f) 48%, transparent);
  color: var(--elp-surface, #fff);
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 1px;
  opacity: 0;
  transition: opacity 0.2s ease;
}

.course-card:hover .cover-overlay,
.course-card:focus-within .cover-overlay {
  opacity: 1;
}

.course-copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  padding: 16px;
}

.title-row h2 {
  display: -webkit-box;
  min-height: 44px;
  margin: 0;
  overflow: hidden;
  color: var(--elp-text, #172033);
  font-size: 17px;
  line-height: 1.45;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.course-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 8px 0 0;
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

.summary {
  display: -webkit-box;
  min-height: 40px;
  margin: 10px 0 0;
  overflow: hidden;
  color: var(--elp-muted, #64748b);
  font-size: 13px;
  line-height: 1.55;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.rating-row {
  display: flex;
  min-height: 20px;
  align-items: center;
  gap: 4px;
  margin-top: 12px;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
}

.rating-stars {
  display: inline-flex;
  gap: 0;
  margin-right: 3px;
}

.rating-stars svg {
  width: 11px;
  height: 11px;
  fill: #e5e7eb;
}

.rating-stars svg.filled {
  fill: #f59e0b;
}

.rating-value {
  color: var(--elp-text, #172033);
  font-size: 13px;
}

.rating-unit,
.rating-count {
  color: var(--elp-muted, #64748b);
}

.rating-count {
  margin-left: 5px;
}

.no-rating {
  color: var(--elp-muted, #64748b);
}

.course-facts {
  display: flex;
  flex-wrap: wrap;
  gap: 7px 12px;
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px solid var(--elp-border, #e5eaf2);
}

.course-facts > span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
}

.course-facts svg,
.learning-count svg {
  width: 15px;
  height: 15px;
  flex-shrink: 0;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.7;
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

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: auto;
  padding-top: 16px;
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
  .course-card,
  .cover img,
  .cover-overlay {
    transition: none;
  }

  .course-card:hover,
  .course-card:focus-within,
  .course-card:hover .cover img {
    transform: none;
  }
}
</style>
