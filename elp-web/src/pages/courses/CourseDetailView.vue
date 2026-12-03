<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import { getCourseDetail } from '@/api/courses/catalog'
import type { CourseDetailData, LearningAction } from '@/api/courses/types'
import { describeManagementError } from '@/api/management/courses'
import CourseComments from '@/components/course/CourseComments.vue'
import CourseDirectory from '@/components/course/CourseDirectory.vue'
import QuizEntryLink from '@/components/quiz/QuizEntryLink.vue'
import { PERMISSIONS } from '@/router/modules/permissions'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
// 独立评论管理页已隐藏，处置能力内联到课程评论区；后端仍独立校验 review:moderate。
const canModerateComments = computed(() => userStore.hasPermission(PERMISSIONS.reviewModerate))
const courseId = ref('')
const detail = ref<CourseDetailData | null>(null)
const selectedVideoId = ref('')
const loading = ref(false)
const errorMessage = ref('')
const statusText = ref('正在加载课程详情……')
const coverFailed = ref(false)
let loadGeneration = 0

const actionLabel = computed<Record<LearningAction, string>>(() => ({
  START: '开始学习',
  CONTINUE: '继续学习',
  REVIEW: '复习课程',
}))

const selectedVideo = computed(() =>
  detail.value?.chapters
    .flatMap((chapter) => chapter.videos)
    .find((video) => video.id === selectedVideoId.value) ?? null,
)
const totalDurationText = computed(() =>
  detail.value ? formatDuration(detail.value.course.totalDurationSec) : '—',
)
const lecturerInitial = computed(() =>
  Array.from(detail.value?.course.lecturer.displayName.trim() ?? '')[0]?.toUpperCase() ?? '讲',
)

function formatDuration(value: number): string {
  const total = Math.max(0, Math.round(value))
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const seconds = total % 60
  if (hours > 0) {
    return minutes > 0 ? `${hours} 小时 ${minutes} 分钟` : `${hours} 小时`
  }
  if (minutes > 0) {
    return seconds > 0 ? `${minutes} 分钟 ${seconds} 秒` : `${minutes} 分钟`
  }
  return `${seconds} 秒`
}

function formatDate(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(date)
}

watch(
  () => detail.value?.course.cover.url,
  () => {
    coverFailed.value = false
  },
)

async function loadDetail(): Promise<void> {
  const requestedCourseId = courseId.value
  const generation = ++loadGeneration
  if (!requestedCourseId) {
    loading.value = false
    return
  }
  loading.value = true
  errorMessage.value = ''
  statusText.value = '正在加载课程详情……'
  try {
    const data = await getCourseDetail(requestedCourseId)
    if (generation !== loadGeneration) return
    detail.value = data
    selectedVideoId.value =
      data.learning.nextVideoId ?? data.chapters[0]?.videos[0]?.id ?? ''
    statusText.value = '课程详情已加载。'
  } catch (error) {
    if (generation !== loadGeneration) return
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation(`/courses/${requestedCourseId}`))
      return
    }
    const display = describeManagementError(error)
    if (display.code === 'COURSE_NOT_FOUND') {
      await router.replace('/404')
      return
    }
    // 与 CourseLearnView/CourseEditView/CoursePreviewView 保持一致的跨模块授权分支。
    if (display.code === 'FORBIDDEN') {
      await router.replace('/403')
      return
    }
    errorMessage.value = display.message
    statusText.value = '课程详情加载失败，请重试。'
  } finally {
    if (generation === loadGeneration) loading.value = false
  }
}

function startLearning(): void {
  if (!courseId.value) return
  void router.push({
    path: `/courses/${courseId.value}/learn`,
    query: selectedVideoId.value ? { video: selectedVideoId.value } : {},
  })
}

function goCenter(): void {
  void router.push('/courses')
}

watch(
  () => route.params.courseId,
  () => {
    courseId.value = typeof route.params.courseId === 'string' ? route.params.courseId : ''
    detail.value = null
    selectedVideoId.value = ''
    coverFailed.value = false
    void loadDetail()
  },
)

onBeforeUnmount(() => {
  loadGeneration += 1
})

onMounted(() => {
  courseId.value = typeof route.params.courseId === 'string' ? route.params.courseId : ''
  void loadDetail()
})
</script>

<template>
  <main class="course-detail page-stack">
    <header class="page-heading course-page-heading">
      <div class="page-heading-copy">
        <div v-if="detail" class="hero-kicker">
          <el-tag type="primary" effect="plain" size="small">{{ detail.course.category.name }}</el-tag>
          <el-tag v-if="detail.course.sensitivity === 'SENSITIVE'" type="warning" size="small">敏感课程</el-tag>
        </div>
        <h1 id="course-title">{{ detail?.course.title ?? '课程详情' }}</h1>
        <p v-if="detail" class="muted">
          讲师：{{ detail.course.lecturer.displayName }} · {{ detail.course.summary }}
        </p>
        <p v-else class="muted">查看课程目录、讲师与学习进度。</p>
      </div>
      <div class="page-actions course-page-actions">
        <el-button plain @click="goCenter">返回课程中心</el-button>
        <el-button v-if="detail" type="primary" @click="startLearning">
          {{ actionLabel[detail.learning.action] }}
        </el-button>
        <p v-if="detail && selectedVideo" class="selected-hint">将从「{{ selectedVideo.title }}」开始</p>
      </div>
    </header>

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
      <section class="course-overview surface-panel" aria-label="课程概览">
        <div
          class="cover-frame"
          role="img"
          :aria-label="`${detail.course.title} 课程封面`"
        >
          <img
            v-if="detail.course.cover.url && !coverFailed"
            :src="detail.course.cover.url"
            alt=""
            @error="coverFailed = true"
          />
          <div v-else class="cover-placeholder">
            <span class="placeholder-mark" aria-hidden="true"></span>
            <span>暂无封面</span>
          </div>
          <span class="cover-badge">课程封面</span>
        </div>

        <div class="overview-content">
          <dl class="hero-stats" aria-label="课程数据概览">
            <div>
              <dt>视频数量</dt>
              <dd>{{ detail.course.videoCount }}<small>个</small></dd>
            </div>
            <div>
              <dt>总时长</dt>
              <dd class="duration-value">{{ totalDurationText }}</dd>
            </div>
            <div>
              <dt>学习人数</dt>
              <dd>{{ detail.course.learnerCount }}<small>人</small></dd>
            </div>
            <div>
              <dt>课程评分</dt>
              <dd class="rating-value">
                {{ detail.course.averageRating === null ? '暂无评分' : `${detail.course.averageRating} 分` }}
              </dd>
            </div>
          </dl>

          <div class="learning-row">
            <div class="learning-count" aria-label="视频完成数量">
              <span>学习进度</span>
              <strong>已完成视频 {{ detail.learning.completedVideoCount }} / 有效视频 {{ detail.learning.totalVideoCount }}</strong>
            </div>
            <span class="learning-note">连续正向播放才计入有效学习时长</span>
          </div>
        </div>
      </section>

      <QuizEntryLink
        :course-id="detail.course.id"
        :show="detail.quiz !== null && detail.viewerCapabilities.canTakeQuiz"
      />

      <div class="detail-layout">
        <div class="detail-main">
          <section class="panel directory-card" aria-label="课程章节目录">
            <CourseDirectory
              :chapters="detail.chapters"
              :selected-video-id="selectedVideoId"
              @select="selectedVideoId = $event"
            />
          </section>

          <section class="panel intro-card" aria-labelledby="course-intro-title">
            <div class="panel-heading">
              <p class="eyebrow">COURSE OVERVIEW</p>
              <h2 id="course-intro-title">课程介绍</h2>
            </div>
            <p class="course-summary">{{ detail.course.summary }}</p>
            <div class="assist-note" :class="{ sensitive: detail.course.sensitivity === 'SENSITIVE' }">
              <span class="note-mark" aria-hidden="true">i</span>
              <div>
                <h3>学习辅助</h3>
                <p v-if="detail.course.sensitivity === 'SENSITIVE'" class="muted">
                  敏感课程已禁用学习辅助和 AI 生成入口。
                </p>
                <p v-else class="muted">学习辅助状态：{{ detail.learningAssist.status }}。</p>
              </div>
            </div>
          </section>
        </div>

        <aside class="course-sidebar" aria-label="讲师与课程信息">
          <section class="panel lecturer-card" aria-labelledby="lecturer-title">
            <p class="eyebrow">LECTURER</p>
            <div class="lecturer-profile">
              <div class="lecturer-avatar" aria-hidden="true">{{ lecturerInitial }}</div>
              <div>
                <h2 id="lecturer-title">课程讲师</h2>
                <p class="lecturer-name">{{ detail.course.lecturer.displayName }}</p>
              </div>
            </div>
            <p class="sidebar-description">课程内容由该讲师负责维护，学习问题可通过课程评论区反馈。</p>
          </section>

          <section class="panel facts-card" aria-labelledby="course-facts-title">
            <div class="panel-heading compact">
              <p class="eyebrow">COURSE FACTS</p>
              <h2 id="course-facts-title">课程事实</h2>
            </div>
            <dl class="course-facts">
              <div>
                <dt>课程分类</dt>
                <dd>{{ detail.course.category.name }}</dd>
              </div>
              <div>
                <dt>视频数量</dt>
                <dd>{{ detail.course.videoCount }} 个</dd>
              </div>
              <div>
                <dt>课程总时长</dt>
                <dd>{{ totalDurationText }}</dd>
              </div>
              <div>
                <dt>学习人数</dt>
                <dd>{{ detail.course.learnerCount }} 人</dd>
              </div>
              <div>
                <dt>评分数</dt>
                <dd>{{ detail.course.ratingCount }} 人</dd>
              </div>
              <div>
                <dt>发布时间</dt>
                <dd>{{ formatDate(detail.course.publishedAt) }}</dd>
              </div>
            </dl>
          </section>
        </aside>
      </div>

      <div class="feedback-stack" aria-label="课程评论区">
        <section class="panel">
          <CourseComments
            :course-id="detail.course.id"
            :can-comment="detail.viewerCapabilities.canComment"
            :can-reply-comments="detail.viewerCapabilities.canReplyComments"
            :can-moderate="canModerateComments"
            :lecturer-id="detail.course.lecturer.id"
          />
        </section>
      </div>
    </template>
  </main>
</template>

<style scoped>
.course-detail {
  display: grid;
  gap: 20px;
  color: var(--elp-text, #172033);
}

.page-status {
  min-height: 22px;
  margin: 0;
  color: var(--elp-muted, #64748b);
  font-size: 13px;
}

.course-overview {
  display: grid;
  grid-template-columns: 300px minmax(0, 1fr);
  align-items: stretch;
  gap: 28px;
  padding: 22px;
}

.cover-frame {
  position: relative;
  align-self: stretch;
  min-height: 240px;
  overflow: hidden;
  border-radius: 12px;
  background: linear-gradient(145deg, var(--elp-navy, #101d3f), var(--elp-primary-dark, #1d4ed8));
}

.cover-frame img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.cover-placeholder {
  display: grid;
  width: 100%;
  height: 100%;
  min-height: 240px;
  place-content: center;
  justify-items: center;
  gap: 16px;
  color: rgba(255, 255, 255, 0.78);
  font-size: 14px;
}

.placeholder-mark {
  position: relative;
  display: block;
  width: 62px;
  height: 46px;
  border: 2px solid rgba(255, 255, 255, 0.7);
  border-radius: 6px;
}

.placeholder-mark::before {
  position: absolute;
  top: 9px;
  left: 50%;
  width: 0;
  height: 0;
  border-top: 7px solid transparent;
  border-bottom: 7px solid transparent;
  border-left: 11px solid rgba(255, 255, 255, 0.85);
  content: '';
  transform: translateX(-40%);
}

.cover-badge {
  position: absolute;
  bottom: 12px;
  left: 12px;
  padding: 5px 9px;
  border: 1px solid rgba(255, 255, 255, 0.24);
  border-radius: 999px;
  background: rgba(16, 29, 63, 0.64);
  color: #fff;
  font-size: 11px;
  backdrop-filter: blur(8px);
}

.overview-content {
  display: flex;
  min-width: 0;
  flex-direction: column;
  justify-content: center;
}

.hero-kicker {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 10px;
}

.course-page-heading .muted {
  display: -webkit-box;
  overflow: hidden;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.course-page-actions {
  align-items: flex-end;
  flex-direction: column;
}

.hero-stats {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 12px;
  margin: 0;
}

.hero-stats > div {
  min-width: 0;
  padding: 12px 14px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 10px;
  background: rgba(245, 247, 251, 0.76);
}

.hero-stats dt {
  color: var(--elp-muted, #64748b);
  font-size: 12px;
}

.hero-stats dd {
  margin: 7px 0 0;
  overflow: hidden;
  color: var(--elp-navy, #101d3f);
  font-size: 21px;
  font-weight: 700;
  line-height: 1.35;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hero-stats dd small {
  margin-left: 3px;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
  font-weight: 400;
}

.hero-stats dd.duration-value {
  font-size: 16px;
  line-height: 1.9;
}

.hero-stats dd.rating-value {
  color: var(--elp-primary-dark, #1d4ed8);
  font-size: 16px;
  line-height: 1.9;
}

.learning-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  margin-top: 20px;
  padding-top: 20px;
  border-top: 1px solid var(--elp-border, #e5eaf2);
}

.learning-count {
  display: grid;
  gap: 5px;
  min-width: 0;
}

.learning-count span {
  color: var(--elp-muted, #64748b);
  font-size: 12px;
}

.learning-count strong {
  color: var(--elp-navy, #101d3f);
  font-size: 14px;
  font-weight: 600;
}

.learning-note {
  flex: 0 0 auto;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
}

.selected-hint {
  max-width: 280px;
  margin: 0;
  overflow: hidden;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.detail-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 300px;
  align-items: start;
  gap: 20px;
}

.detail-main {
  display: grid;
  gap: 20px;
  min-width: 0;
}

.panel,
.feedback-stack {
  min-width: 0;
}

.panel {
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: var(--elp-radius, 16px);
  background: var(--elp-surface, #fff);
  box-shadow: var(--elp-shadow-soft, 0 4px 16px rgb(15 23 42 / 5%));
}

.panel {
  padding: 24px;
}

.course-sidebar {
  position: sticky;
  top: 84px;
  display: grid;
  gap: 20px;
  min-width: 0;
}

.panel-heading {
  margin-bottom: 18px;
}

.panel-heading.compact {
  margin-bottom: 14px;
}

.eyebrow {
  margin: 0 0 5px;
  color: var(--elp-primary, #2563eb);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.14em;
}

.panel-heading h2,
.lecturer-card h2 {
  margin: 0;
  color: var(--elp-navy, #101d3f);
  font-size: 19px;
}

.directory-card {
  padding-top: 20px;
}

.directory-card :deep(.directory h2) {
  margin: 0 0 16px;
  color: var(--elp-navy, #101d3f);
  font-size: 19px;
}

.directory-card :deep(.directory .empty),
.directory-card :deep(.video-row small) {
  color: var(--elp-muted, #64748b);
}

.directory-card :deep(.chapter h3) {
  color: var(--elp-text, #172033);
}

.directory-card :deep(.video-row) {
  margin-top: 8px;
  padding: 12px 14px;
  border-color: var(--elp-border, #e5eaf2);
  border-radius: 10px;
  background: var(--elp-surface, #fff);
  color: var(--elp-text, #172033);
  transition: border-color 0.16s ease, background-color 0.16s ease;
}

.directory-card :deep(.video-row:hover),
.directory-card :deep(.video-row.selected) {
  border-color: var(--elp-primary, #2563eb);
  background: rgba(37, 99, 235, 0.07);
}

.directory-card :deep(.video-row:focus-visible) {
  border-color: var(--elp-primary, #2563eb);
  outline: 3px solid rgba(37, 99, 235, 0.24);
  outline-offset: 2px;
}

.course-summary {
  margin: 0;
  color: var(--elp-text, #172033);
  font-size: 14px;
  line-height: 1.9;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}

.assist-note {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-top: 22px;
  padding: 16px;
  border: 1px solid rgba(37, 99, 235, 0.16);
  border-radius: 12px;
  background: rgba(37, 99, 235, 0.06);
}

.assist-note.sensitive {
  border-color: #fde68a;
  background: #fffbeb;
}

.note-mark {
  display: grid;
  flex: 0 0 auto;
  width: 24px;
  height: 24px;
  place-items: center;
  border-radius: 50%;
  background: var(--elp-primary, #2563eb);
  color: #fff;
  font-family: Georgia, serif;
  font-size: 15px;
  font-weight: 700;
}

.sensitive .note-mark {
  background: #d97706;
}

.assist-note h3 {
  margin: 1px 0 5px;
  color: var(--elp-navy, #101d3f);
  font-size: 14px;
}

.muted {
  margin: 0;
  color: var(--elp-muted, #64748b);
  font-size: 13px;
  line-height: 1.7;
}

.lecturer-profile {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-top: 14px;
}

.lecturer-avatar {
  display: grid;
  flex: 0 0 auto;
  width: 54px;
  height: 54px;
  place-items: center;
  border-radius: 50%;
  background: linear-gradient(135deg, var(--elp-primary, #2563eb), var(--elp-navy, #101d3f));
  color: #fff;
  font-size: 21px;
  font-weight: 700;
}

.lecturer-name {
  margin: 5px 0 0;
  color: var(--elp-text, #172033);
  font-size: 15px;
  font-weight: 600;
  overflow-wrap: anywhere;
}

.sidebar-description {
  margin: 16px 0 0;
  padding-top: 16px;
  border-top: 1px solid var(--elp-border, #e5eaf2);
  color: var(--elp-muted, #64748b);
  font-size: 13px;
  line-height: 1.7;
}

.course-facts {
  display: grid;
  gap: 0;
  margin: 0;
}

.course-facts > div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 16px;
  padding: 11px 0;
  border-bottom: 1px solid var(--elp-border, #e5eaf2);
}

.course-facts > div:last-child {
  border-bottom: 0;
}

.course-facts dt {
  flex: 0 0 auto;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
}

.course-facts dd {
  margin: 0;
  color: var(--elp-text, #172033);
  font-size: 13px;
  font-weight: 600;
  text-align: right;
  overflow-wrap: anywhere;
}

.feedback-stack {
  display: grid;
  gap: 20px;
}

@media (max-width: 1040px) {
  .detail-layout {
    grid-template-columns: 1fr;
  }

  .course-sidebar {
    position: static;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 820px) {
  .course-overview {
    grid-template-columns: 1fr;
  }

  .cover-frame,
  .cover-placeholder {
    min-height: 220px;
  }

  .cover-frame {
    aspect-ratio: 16 / 9;
  }
}

@media (max-width: 640px) {
  .course-overview,
  .panel,
  .reviews-card {
    padding: 18px;
  }

  .course-sidebar {
    grid-template-columns: 1fr;
  }

  .hero-stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .learning-row {
    align-items: stretch;
    flex-direction: column;
  }

  .course-page-heading {
    align-items: stretch;
    flex-direction: column;
  }

  .course-page-actions {
    align-items: stretch;
    width: 100%;
  }

  .course-page-actions :deep(.el-button) {
    width: 100%;
  }

  .selected-hint {
    max-width: none;
    text-align: center;
  }
}
</style>
