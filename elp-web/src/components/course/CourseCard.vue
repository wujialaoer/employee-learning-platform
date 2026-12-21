<script setup lang="ts">
import { computed, ref, watch } from 'vue'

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

/* 十分制评分展示：按四舍五入点亮星级，未点亮的为灰色 */
const filledStars = computed(() =>
  props.course.averageRating === null ? 0 : Math.round(props.course.averageRating),
)

function formatDuration(seconds: number): string {
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return `${minutes} 分钟`
  return `${Math.floor(minutes / 60)} 小时 ${minutes % 60} 分钟`
}
</script>

<template>
  <article class="ui-course course-card">
    <div class="ui-cv">
      <button
        type="button"
        class="cover"
        :aria-label="`查看《${course.title}》课程详情${course.sensitivity === 'SENSITIVE' ? '（敏感课程）' : ''}`"
        @click="emit('detail', course.id)"
      >
        <img v-if="course.cover.url && !coverFailed" :src="course.cover.url" alt="" @error="coverFailed = true" />
        <span v-else class="cover-placeholder">暂无封面</span>
      </button>
      <div class="ui-bs">
        <el-tag size="small" type="info">课程</el-tag>
        <el-tag v-if="course.sensitivity === 'SENSITIVE'" size="small" type="danger">敏感</el-tag>
      </div>
    </div>

    <div class="copy ui-bd">
      <h3 :title="course.title">{{ course.title }}</h3>
      <div class="ui-mt">
        <span>{{ course.category.name }}</span>
        <span>{{ course.lecturer.displayName }}</span>
      </div>
      <p class="intro">{{ course.summary }}</p>

      <div class="fact-line">
        <template v-if="course.averageRating !== null">
          <span class="ui-stars" aria-hidden="true">
            {{ '★'.repeat(filledStars) }}<span class="off">{{ '★'.repeat(10 - filledStars) }}</span>
          </span>
          <span>{{ course.averageRating }}（{{ course.ratingCount }} 人评分）</span>
        </template>
        <span v-else>暂无评分</span>
      </div>
      <div class="fact-line facts">
        <span>{{ course.learnerCount }} 人学习</span>
        <span>{{ course.videoCount }} 个视频</span>
        <span>{{ formatDuration(course.totalDurationSec) }}</span>
      </div>
      <div class="fact-line">
        已完成视频 {{ course.learning.completedVideoCount }} / 有效视频 {{ course.learning.totalVideoCount }}
      </div>

      <div class="ui-ft">
        <el-button type="primary" size="small" @click="emit('action', course.id, course.learning.action)">
          {{ actionLabels[course.learning.action] }}
        </el-button>
        <el-button link type="primary" @click="emit('detail', course.id)">查看详情</el-button>
      </div>
    </div>
  </article>
</template>

<style scoped>
/* 设计稿 05-课程中心：课程卡片 = 封面 + 标题 + 分类·讲师 + 简介 + 星级 + 事实 + 学习进度 + 操作 */
.course-card {
  display: flex;
  height: 100%;
  min-width: 0;
  flex-direction: column;
}

.ui-cv {
  position: relative;
  overflow: hidden;
}

.cover {
  display: block;
  width: 100%;
  height: 100%;
  padding: 0;
  border: 0;
  background: transparent;
  cursor: pointer;
}

.cover img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.cover-placeholder {
  display: grid;
  height: 100%;
  place-items: center;
  color: var(--elp-muted);
  font-size: 12px;
}

.ui-bs {
  position: absolute;
  top: 10px;
  left: 10px;
  display: flex;
  gap: 6px;
  pointer-events: none;
}

.copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
}

.copy h3 {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ui-mt span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.intro,
.fact-line {
  margin: 6px 0 0;
  color: var(--elp-muted);
  font-size: 12px;
}

.intro {
  display: -webkit-box;
  height: 38px;
  overflow: hidden;
  line-height: 1.6;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.fact-line {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--elp-text-secondary);
}

.facts span {
  white-space: nowrap;
}

.copy .ui-ft {
  margin-top: auto;
  padding-top: 12px;
}

.cover:focus-visible {
  outline-offset: -2px;
}
</style>
