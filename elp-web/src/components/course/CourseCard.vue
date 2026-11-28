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
    <div class="cover" aria-label="课程封面">
      <img v-if="course.cover.url && !coverFailed" :src="course.cover.url" alt="" @error="coverFailed = true" />
      <span v-else>暂无封面</span>
    </div>
    <div class="course-copy">
      <div class="title-row">
        <h2>{{ course.title }}</h2>
        <el-tag v-if="course.sensitivity === 'SENSITIVE'" type="warning" size="small">敏感</el-tag>
      </div>
      <p class="muted">{{ course.category.name }} · {{ course.lecturer.displayName }}</p>
      <p class="summary">{{ course.summary }}</p>
      <p class="muted">
        {{ course.videoCount }} 个视频 · {{ formatDuration(course.totalDurationSec) }} ·
        {{ course.learnerCount }} 人学习 · {{ course.averageRating === null ? '暂无评分' : `${course.averageRating} 分` }}
      </p>
      <p class="muted">
        已完成视频 {{ course.learning.completedVideoCount }} / 有效视频 {{ course.learning.totalVideoCount }}
      </p>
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
  gap: 18px;
  padding: 18px;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  background: #fff;
}

.cover {
  display: grid;
  flex: 0 0 190px;
  height: 130px;
  place-items: center;
  overflow: hidden;
  border-radius: 8px;
  background: #f3f4f6;
  color: #9ca3af;
}

.cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.course-copy {
  min-width: 0;
  flex: 1;
}

.title-row,
.actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.title-row h2 {
  margin: 0;
  font-size: 18px;
}

.muted,
.summary {
  margin: 8px 0 0;
  color: #6b7280;
  font-size: 13px;
}

.summary {
  display: -webkit-box;
  overflow: hidden;
  color: #374151;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.actions {
  margin-top: 14px;
}

@media (max-width: 720px) {
  .course-card {
    flex-direction: column;
  }

  .cover {
    flex-basis: auto;
    width: 100%;
  }
}
</style>
