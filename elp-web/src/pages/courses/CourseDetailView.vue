<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { getCourseDetail } from '@/api/courses/catalog'
import type { CourseDetailData, LearningAction } from '@/api/courses/types'
import { describeManagementError } from '@/api/management/courses'
import CourseDirectory from '@/components/course/CourseDirectory.vue'
import CourseReviews from '@/components/course/CourseReviews.vue'
import QuizEntryLink from '@/components/quiz/QuizEntryLink.vue'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const courseId = ref('')
const detail = ref<CourseDetailData | null>(null)
const selectedVideoId = ref('')
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载课程详情……')
const coverFailed = ref(false)

const actionLabel = computed<Record<LearningAction, string>>(() => ({
  START: '开始学习',
  CONTINUE: '继续学习',
  REVIEW: '复习课程',
}))

watch(
  () => detail.value?.course.cover.url,
  () => {
    coverFailed.value = false
  },
)

async function loadDetail(): Promise<void> {
  if (!courseId.value || loading.value) return
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载课程详情……'
  try {
    const data = await getCourseDetail(courseId.value)
    detail.value = data
    selectedVideoId.value =
      data.learning.nextVideoId ?? data.chapters[0]?.videos[0]?.id ?? ''
    statusText.value = '课程详情已加载。'
  } catch (error) {
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation(`/courses/${courseId.value}`))
      return
    }
    const display = describeManagementError(error)
    if (display.code === 'COURSE_NOT_FOUND') {
      await router.replace('/404')
      return
    }
    errorMessage.value = display.message
    statusText.value = '课程详情加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

function startLearning(): void {
  if (courseId.value) void router.push(`/courses/${courseId.value}/learn`)
}

function goCenter(): void {
  void router.push('/courses')
}

watch(
  () => route.params.courseId,
  () => {
    courseId.value = typeof route.params.courseId === 'string' ? route.params.courseId : ''
    detail.value = null
    void loadDetail()
  },
)

onMounted(() => {
  courseId.value = typeof route.params.courseId === 'string' ? route.params.courseId : ''
  void loadDetail()
})
</script>

<template>
  <main class="page-stack course-detail">
    <el-button class="back" type="info" plain @click="goCenter">返回课程中心</el-button>
    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="errorMessage"
      type="error"
      :closable="false"
      show-icon
      title="课程详情加载失败"
      :description="errorMessage"
    >
      <el-button type="primary" plain :loading="loading" @click="loadDetail">重新加载</el-button>
    </el-alert>
    <el-skeleton v-if="loading && !detail" :rows="8" animated />

    <template v-else-if="detail">
      <section class="hero" aria-labelledby="course-title">
        <div class="cover" aria-label="课程封面">
          <img v-if="detail.course.cover.url && !coverFailed" :src="detail.course.cover.url" alt="" @error="coverFailed = true" />
          <span v-else>暂无封面</span>
        </div>
        <div class="hero-copy">
          <div class="title-row">
            <h1 id="course-title">{{ detail.course.title }}</h1>
            <el-tag v-if="detail.course.sensitivity === 'SENSITIVE'" type="warning" size="small">敏感</el-tag>
          </div>
          <p class="muted">{{ detail.course.category.name }} · {{ detail.course.lecturer.displayName }}</p>
          <p class="summary">{{ detail.course.summary }}</p>
          <p class="muted">
            {{ detail.course.videoCount }} 个视频 · {{ detail.course.learnerCount }} 人学习 ·
            {{ detail.course.averageRating === null ? '暂无评分' : `${detail.course.averageRating} 分` }}
          </p>
          <p class="muted">
            已完成视频 {{ detail.learning.completedVideoCount }} / 有效视频 {{ detail.learning.totalVideoCount }}
          </p>
          <el-button type="primary" @click="startLearning">{{ actionLabel[detail.learning.action] }}</el-button>
        </div>
      </section>

      <QuizEntryLink
        :course-id="detail.course.id"
        :show="detail.quiz !== null && detail.viewerCapabilities.canTakeQuiz"
      />

      <div class="detail-grid">
        <el-card class="directory-card">
          <CourseDirectory
            :chapters="detail.chapters"
            :selected-video-id="selectedVideoId"
            @select="selectedVideoId = $event"
          />
        </el-card>
        <el-card class="intro-card">
          <h2>课程介绍</h2>
          <p class="summary">{{ detail.course.summary }}</p>
          <h2>学习辅助</h2>
          <p v-if="detail.course.sensitivity === 'SENSITIVE'" class="muted">敏感课程已禁用学习辅助和 AI 生成入口。</p>
          <p v-else class="muted">学习辅助状态：{{ detail.learningAssist.status }}。</p>
        </el-card>
      </div>

      <el-card class="reviews-card">
        <CourseReviews :course-id="detail.course.id" :can-review="detail.viewerCapabilities.canReview" />
      </el-card>
    </template>
  </main>
</template>

<style scoped>
.page-stack {
  display: grid;
  gap: 18px;
  max-width: 1200px;
  margin: 0 auto;
  padding: 24px 18px;
}

.back {
  justify-self: start;
}

.page-status {
  min-height: 22px;
  margin: 0;
  color: #374151;
}

.hero,
.detail-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 2fr);
  gap: 20px;
}

.hero {
  grid-template-columns: 280px minmax(0, 1fr);
  padding: 20px;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  background: #fff;
}

.cover {
  display: grid;
  min-height: 180px;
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

.title-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.title-row h1,
.intro-card h2 {
  margin: 0 0 10px;
  font-size: 20px;
}

.muted,
.summary {
  color: #6b7280;
  font-size: 14px;
}

.summary {
  white-space: pre-wrap;
}

.directory-card,
.intro-card {
  min-width: 0;
}

@media (max-width: 860px) {
  .hero,
  .detail-grid {
    grid-template-columns: 1fr;
  }
}
</style>
