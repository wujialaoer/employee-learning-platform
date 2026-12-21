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

const learningStatusLabels: Record<string, string> = {
  NOT_STARTED: '未开始',
  IN_PROGRESS: '学习中',
  COMPLETED: '已完成',
}
type TagType = 'primary' | 'success' | 'warning' | 'danger' | 'info'

/* 学习辅助状态 → 标签：可用 / 生成中 / 暂无内容 / 生成失败 / 不可用 */
function assistTag(status: string): { label: string; type: TagType } {
  if (status === 'READY') return { label: '可用', type: 'success' }
  if (status === 'PENDING' || status === 'PROCESSING') return { label: '生成中', type: 'warning' }
  if (status === 'FAILED') return { label: '生成失败', type: 'danger' }
  if (status === 'EMPTY') return { label: '暂无内容', type: 'info' }
  return { label: '不可用', type: 'info' }
}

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
  <main class="course-detail">
    <p class="sr-only" role="status" aria-live="polite">{{ statusText }}</p>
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
      <div class="acts-row">
        <el-button link type="primary" @click="goCenter">返回课程中心</el-button>
        <div class="acts-right">
          <span v-if="selectedVideo" class="ui-hint">将从「{{ selectedVideo.title }}」开始</span>
          <el-button type="primary" @click="startLearning">
            {{ actionLabel[detail.learning.action] }}
          </el-button>
        </div>
      </div>

      <section class="ui-card course-overview" aria-label="课程概览">
        <div class="ui-card-b overview">
          <div class="ov-cv" role="img" :aria-label="`${detail.course.title} 课程封面`">
            <img
              v-if="detail.course.cover.url && !coverFailed"
              :src="detail.course.cover.url"
              alt=""
              @error="coverFailed = true"
            />
            <span v-else>暂无封面</span>
          </div>
          <div class="overview-content">
            <div class="ov-title">
              <h1 id="course-title">{{ detail.course.title }}</h1>
              <el-tag size="small" type="info">{{ detail.course.category.name }}</el-tag>
              <el-tag size="small" :type="detail.course.sensitivity === 'SENSITIVE' ? 'danger' : 'info'">
                {{ detail.course.sensitivity === 'SENSITIVE' ? '敏感课程' : '普通课程' }}
              </el-tag>
            </div>
            <div class="ov-meta">
              <span>视频数量 {{ detail.course.videoCount }}</span>
              <span>总时长 {{ totalDurationText }}</span>
              <span>学习人数 {{ detail.course.learnerCount }}</span>
              <span>
                课程评分
                {{ detail.course.averageRating === null ? '暂无评分' : `${detail.course.averageRating} 分（${detail.course.ratingCount} 人评分）` }}
              </span>
            </div>
            <p class="ov-summary">{{ detail.course.summary }}</p>
            <div class="ov-ft">
              <el-tag size="small">
                {{ learningStatusLabels[detail.learning.status] ?? detail.learning.status }} · 已完成视频
                {{ detail.learning.completedVideoCount }} / 有效视频 {{ detail.learning.totalVideoCount }}
              </el-tag>
              <span class="ui-hint">连续正向播放才计入有效学习时长</span>
            </div>
          </div>
        </div>
      </section>

      <QuizEntryLink
        class="detail-quiz"
        :course-id="detail.course.id"
        :show="detail.quiz !== null && detail.viewerCapabilities.canTakeQuiz"
      />

      <div class="ui-cols detail-layout">
        <div class="ui-stack detail-main">
          <section class="ui-card directory-card" aria-label="课程章节目录">
            <div class="ui-card-h">
              <h2>章节目录</h2>
              <span class="ui-meta">
                已完成视频 {{ detail.learning.completedVideoCount }} / 有效视频 {{ detail.learning.totalVideoCount }}
              </span>
            </div>
            <CourseDirectory
              :heading="false"
              :chapters="detail.chapters"
              :selected-video-id="selectedVideoId"
              @select="selectedVideoId = $event"
            />
          </section>

          <section class="ui-card intro-card" aria-labelledby="course-intro-title">
            <div class="ui-card-h"><h2 id="course-intro-title">课程介绍</h2></div>
            <div class="ui-card-b">
              <p class="course-summary">{{ detail.course.summary }}</p>
            </div>
          </section>

          <section class="ui-card assist-card" aria-labelledby="assist-title">
            <div class="ui-card-h">
              <h2 id="assist-title">学习辅助状态</h2>
              <el-tag size="small" type="info">{{ detail.course.sensitivity === 'SENSITIVE' ? '敏感课程' : '普通课程' }}</el-tag>
            </div>
            <div class="ui-card-b">
              <template v-if="detail.course.sensitivity !== 'SENSITIVE'">
                <div class="assist-row">
                  <span>课程摘要与预置问答</span>
                  <el-tag size="small" :type="assistTag(detail.learningAssist.status).type">
                    {{ assistTag(detail.learningAssist.status).label }}
                  </el-tag>
                </div>
                <p class="ui-hint">在播放学习页查看课程摘要、预置问答，并使用实时 AI 问答。</p>
              </template>
              <p v-else class="ui-note warn">
                敏感课程已禁用学习辅助和 AI 生成入口：不调用外部 AI、不生成内容、不写 AI 日志。
              </p>
            </div>
          </section>
        </div>

        <aside class="ui-stack course-sidebar" aria-label="讲师与课程信息">
          <section class="ui-card lecturer-card" aria-labelledby="lecturer-title">
            <div class="ui-card-h"><h2 id="lecturer-title">课程讲师</h2></div>
            <div class="ui-card-b">
              <div class="lecturer-profile">
                <div class="avatar" aria-hidden="true">{{ lecturerInitial }}</div>
                <div class="lecturer-copy">
                  <div class="lecturer-name">{{ detail.course.lecturer.displayName }}</div>
                  <div class="lecturer-sub">{{ detail.course.category.name }} · 讲师</div>
                </div>
              </div>
              <p class="ui-hint">课程内容由该讲师负责维护，学习问题可通过课程评论区反馈。</p>
            </div>
          </section>

          <section class="ui-card facts-card" aria-labelledby="course-facts-title">
            <div class="ui-card-h"><h2 id="course-facts-title">课程事实</h2></div>
            <div class="ui-card-b">
              <dl class="ui-desc">
                <dt>分类</dt>
                <dd>{{ detail.course.category.name }}</dd>
                <dt>视频数</dt>
                <dd>{{ detail.course.videoCount }}</dd>
                <dt>总时长</dt>
                <dd>{{ totalDurationText }}</dd>
                <dt>学习人数</dt>
                <dd>{{ detail.course.learnerCount }}</dd>
                <dt>评分数</dt>
                <dd>{{ detail.course.ratingCount }}</dd>
                <dt>发布时间</dt>
                <dd>{{ formatDate(detail.course.publishedAt) }}</dd>
              </dl>
            </div>
          </section>
        </aside>
      </div>

      <section class="ui-card feedback-stack" aria-label="课程评论区">
        <CourseComments
          :course-id="detail.course.id"
          :current-display-name="userStore.user?.displayName"
          :can-comment="detail.viewerCapabilities.canComment"
          :can-reply-comments="detail.viewerCapabilities.canReplyComments"
          :can-moderate="canModerateComments"
          :lecturer-id="detail.course.lecturer.id"
        />
      </section>
    </template>
  </main>
</template>
<style scoped>
/* 设计稿 06-课程详情：操作行 + 概览卡 + 测验条 + 两栏（目录 / 介绍 / 学习辅助 | 讲师 / 事实）+ 评论区 */
.course-detail {
  min-width: 0;
}

.course-detail > * + * {
  margin-top: 16px;
}

.acts-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
}

.acts-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.acts-right .ui-hint {
  margin: 0;
}

.acts-row .el-button + .el-button,
.acts-row .ui-sp + .el-button {
  margin-left: 0;
}

.course-detail > .acts-row + * {
  margin-top: 0;
}

.overview {
  display: flex;
  gap: 20px;
}

.ov-cv {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 240px;
  height: 144px;
  overflow: hidden;
  border-radius: var(--elp-radius);
  background: linear-gradient(135deg, #e8efff, #f4f8ff);
  color: #9db8e8;
  font-size: 32px;
}

.ov-cv img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.overview-content {
  flex: 1;
  min-width: 0;
}

.ov-title {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}

.ov-title h1 {
  margin: 0;
  color: var(--elp-heading);
  font-size: 20px;
  font-weight: 600;
  line-height: 1.4;
}

.ov-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 18px;
  margin: 10px 0 12px;
  color: var(--elp-text-secondary);
  font-size: 13px;
}

.ov-summary {
  margin: 0;
  color: var(--elp-text-secondary);
  font-size: 13px;
  line-height: 1.7;
}

.ov-ft {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 14px;
}

.ov-ft .ui-hint {
  margin: 0;
}

.detail-quiz {
  margin-top: 16px;
}

.directory-card :deep(.directory) {
  padding-bottom: 6px;
}

.course-summary {
  margin: 0;
  color: var(--elp-text-secondary);
  font-size: 13px;
  line-height: 1.9;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.assist-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  color: var(--elp-text-secondary);
  font-size: 13px;
}

.assist-card .ui-hint {
  margin-top: 12px;
}

.lecturer-profile {
  display: flex;
  align-items: center;
  gap: 12px;
}

.lecturer-profile .avatar {
  width: 44px;
  height: 44px;
  font-size: 16px;
}

.lecturer-copy {
  min-width: 0;
}

.lecturer-name {
  font-size: 14px;
  font-weight: 600;
}

.lecturer-sub {
  margin-top: 3px;
  color: var(--elp-muted);
  font-size: 12px;
}

.lecturer-card .ui-hint {
  margin-top: 12px;
}

@media (max-width: 1020px) {
  .overview {
    flex-direction: column;
  }
}
</style>
