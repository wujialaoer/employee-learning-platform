<script setup lang="ts">
import { computed, defineComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { ApiError } from '@/api/client'
import { getCourseDetail } from '@/api/courses/catalog'
import type { CourseDetailData, CourseVideoDirectoryItem } from '@/api/courses/types'
import { createOrResumeLearningSession } from '@/api/learning/session'
import type { LearningSessionData } from '@/api/learning/session'
import { loginLocation } from '@/api/auth/redirect'
import { isSessionLost } from '@/api/auth/auth'
import ChapterDirectory from '@/components/learning/ChapterDirectory.vue'
import AiQuestionDrawer from '@/components/learning/AiQuestionDrawer.vue'
import LearningAssistPanel from '@/components/learning/LearningAssistPanel.vue'
import VideoPlayer from '@/components/learning/VideoPlayer.vue'
import type { PlaybackSample } from '@/components/learning/VideoPlayer.vue'
import QuizEntryLink from '@/components/quiz/QuizEntryLink.vue'
import { useProgressSync } from '@/composables/useProgressSync'
import { useUserStore } from '@/stores/user'

interface ProgressSnapshot {
  videoId: string
  status: 'NOT_STARTED' | 'IN_PROGRESS' | 'COMPLETED'
  positionSec: number
  nextSequence: number
  completed: boolean
}

type SaveReason = 'periodic' | 'pause' | 'seek' | 'ended' | 'switch'

interface ProgressBridge {
  report: (sample: PlaybackSample) => void
  save: (reason: SaveReason) => Promise<void>
  setVideo: (videoId: string) => Promise<void>
  retry: () => Promise<void>
}

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const courseId = ref('')
const detail = ref<CourseDetailData | null>(null)
const session = ref<LearningSessionData | null>(null)
const currentVideoId = ref('')
const initialPosition = ref(0)
const playerKey = ref(0)
const nextSequences = ref<Record<string, number>>({})
const loading = ref(false)
let loadToken = 0
const switching = ref(false)
const playing = ref(false)
const errorMessage = ref('')
const aiDrawerOpen = ref(false)
const syncMessage = ref('进度同步组件尚未组合')
const progressBridge = ref<ProgressBridge | null>(null)
const latestSample = ref<PlaybackSample>({ positionSec: 0, watchedDeltaSec: 0 })
let periodicTimer: ReturnType<typeof setInterval> | null = null
let switchToken = 0

const currentVideo = computed(
  () => detail.value?.chapters.flatMap((chapter) => chapter.videos)
    .find((video) => video.id === currentVideoId.value) ?? null,
)
const completedCount = computed(
  () => detail.value?.chapters.flatMap((chapter) => chapter.videos)
    .filter((video) => video.status === 'COMPLETED').length ?? 0,
)
const totalCount = computed(
  () => detail.value?.chapters.flatMap((chapter) => chapter.videos).length ?? 0,
)
const syncContext = computed(() => ({
  courseId: courseId.value,
  videoId: currentVideoId.value,
  sessionId: session.value?.sessionId ?? '',
  nextSequence: nextSequences.value[currentVideoId.value] ?? 1,
  sample: latestSample.value,
  onProgress: applyProgressSnapshot,
  onSession: (value: LearningSessionData) => { session.value = value },
  onMessage: (message: string) => { syncMessage.value = message },
}))

const ProgressSyncHost = defineComponent({
  emits: ['ready'],
  setup(_, { emit, slots }) {
    const sync = useProgressSync(syncContext)
    onMounted(() => emit('ready', {
      report: sync.report,
      save: sync.save,
      setVideo: sync.setVideo,
      retry: sync.retry,
    }))
    return () => slots.default?.({
      status: sync.status.value,
      message: sync.message.value,
      pendingCount: sync.pendingCount.value,
      retry: sync.retry,
    })
  },
})

function allVideos(): CourseVideoDirectoryItem[] {
  return detail.value?.chapters.flatMap((chapter) => chapter.videos) ?? []
}

function applyProgressSnapshot(snapshot: ProgressSnapshot): void {
  nextSequences.value = { ...nextSequences.value, [snapshot.videoId]: snapshot.nextSequence }
  const video = allVideos().find((item) => item.id === snapshot.videoId)
  if (video) {
    video.status = snapshot.status
    video.lastPositionSec = Math.floor(snapshot.positionSec)
  }
}

function registerBridge(bridge: ProgressBridge | null): void {
  progressBridge.value = bridge
  if (bridge && currentVideoId.value) void bridge.setVideo(currentVideoId.value)
}

function reportSample(sample: PlaybackSample): void {
  if (sample.videoId !== currentVideoId.value) return
  latestSample.value = sample
  progressBridge.value?.report(sample)
}

async function saveCurrent(reason: SaveReason): Promise<void> {
  if (!progressBridge.value) {
    syncMessage.value = '进度同步尚未就绪；播放可继续。'
    return
  }
  try {
    await progressBridge.value.save(reason)
  } catch {
    syncMessage.value = '进度保存失败，已保留待同步状态；播放可继续。'
  }
}

async function loadLearningPage(): Promise<void> {
  const id = courseId.value
  if (!id) return
  // 每次进入/切换学习页递增令牌：迟到响应（旧课程详情或旧会话）不得覆盖新课程
  // 的页面状态，否则周期保存会以错误的 courseId/sessionId 组合发送（D-045 M16）。
  const token = ++loadToken
  loading.value = true
  errorMessage.value = ''
  try {
    const course = await getCourseDetail(id)
    if (token !== loadToken) return
    if (!course.viewerCapabilities.canLearn) throw new ApiError('当前课程不可学习', 'FORBIDDEN')
    detail.value = course
    const requested = typeof route.query.video === 'string' ? route.query.video : ''
    const videoId = requested || course.learning.nextVideoId || allVideos()[0]?.id || ''
    if (!videoId) throw new ApiError('课程暂无启用视频', 'COURSE_NOT_READY')
    const learningSession = await createOrResumeLearningSession(id, videoId)
    if (token !== loadToken) return
    session.value = learningSession
    currentVideoId.value = learningSession.currentVideo.id
    nextSequences.value = { [currentVideoId.value]: learningSession.nextSequence }
    initialPosition.value = learningSession.playback.completed
      ? 0
      : learningSession.playback.recommendedStartSec
    latestSample.value = { positionSec: initialPosition.value, watchedDeltaSec: 0 }
    errorMessage.value = ''
  } catch (error) {
    if (token !== loadToken) return
    if (isSessionLost(error)) {
      userStore.clearSession()
      await router.replace(loginLocation(`/courses/${id}/learn`))
      return
    }
    if (error instanceof ApiError && error.code === 'COURSE_NOT_FOUND') {
      await router.replace('/404')
      return
    }
    if (error instanceof ApiError && error.code === 'FORBIDDEN') {
      await router.replace('/403')
      return
    }
    errorMessage.value = error instanceof Error ? error.message : '学习页加载失败'
  } finally {
    if (token === loadToken) loading.value = false
  }
}

async function switchVideo(videoId: string): Promise<void> {
  if (!detail.value || videoId === currentVideoId.value || switching.value) return
  const token = ++switchToken
  switching.value = true
  playing.value = false
  try {
    await saveCurrent('switch')
    if (token !== switchToken) return
    const video = allVideos().find((item) => item.id === videoId)
    if (!video) return
    currentVideoId.value = videoId
    initialPosition.value = video.status === 'COMPLETED' ? 0 : video.lastPositionSec
    playerKey.value += 1
    latestSample.value = { positionSec: initialPosition.value, watchedDeltaSec: 0 }
    await progressBridge.value?.setVideo(videoId)
    await router.replace({ query: { ...route.query, video: videoId } })
  } finally {
    if (token === switchToken) switching.value = false
  }
}

function continueLastPosition(): void {
  if (!session.value?.playback.resumePositionSec) return
  initialPosition.value = session.value.playback.resumePositionSec
  playerKey.value += 1
  latestSample.value = { positionSec: initialPosition.value, watchedDeltaSec: 0 }
}

watch(
  () => route.params.courseId,
  () => {
    courseId.value = typeof route.params.courseId === 'string' ? route.params.courseId : ''
    detail.value = null
    session.value = null
    aiDrawerOpen.value = false
    currentVideoId.value = ''
    progressBridge.value = null
    void loadLearningPage()
  },
)
onMounted(() => {
  courseId.value = typeof route.params.courseId === 'string' ? route.params.courseId : ''
  void loadLearningPage()
  periodicTimer = setInterval(() => {
    if (playing.value && document.visibilityState === 'visible') void saveCurrent('periodic')
  }, 20_000)
})
onBeforeUnmount(() => {
  switchToken += 1
  if (periodicTimer) clearInterval(periodicTimer)
  void saveCurrent('pause')
})
</script>

<template>
  <main class="learning-page">
    <header class="learning-header">
      <div>
        <h1>{{ detail?.course.title ?? '课程学习' }}</h1>
        <p class="muted">{{ detail?.course.lecturer.displayName }} · {{ detail?.course.category.name }}</p>
      </div>
      <div class="learning-count" aria-label="视频完成数量">
        已完成视频 {{ completedCount }} / {{ totalCount }}
      </div>
    </header>

    <p class="status" role="status" aria-live="polite">
      {{ loading ? '正在恢复学习会话……' : errorMessage || (switching ? '正在切换视频……' : '学习会话已恢复') }}
    </p>
    <p v-if="errorMessage" class="error" role="alert">{{ errorMessage }}</p>
    <el-skeleton v-if="loading && !detail" :rows="8" animated />

    <template v-else-if="detail && session">
      <section class="video-section" aria-labelledby="current-video-title">
        <div class="video-heading">
          <div>
            <h2 id="current-video-title">{{ currentVideo?.title ?? '未选择视频' }}</h2>
            <p class="muted">学习会话：{{ session.sessionId }}</p>
          </div>
          <el-button
            v-if="session.playback.completed && session.playback.resumePositionSec > 0 && initialPosition === 0"
            type="primary"
            plain
            @click="continueLastPosition"
          >继续上次位置（{{ session.playback.resumePositionSec }} 秒）</el-button>
        </div>
        <VideoPlayer
          :key="`${currentVideoId}-${playerKey}`"
          :course-id="courseId"
          :video="currentVideo"
          :initial-position-sec="initialPosition"
          @sample="reportSample"
          @save="saveCurrent($event)"
          @playback-change="playing = $event"
          @ended="playing = false"
          @playback-error="errorMessage = $event"
        />
      </section>

      <QuizEntryLink
        :course-id="courseId"
        :show="detail.quiz !== null && detail.viewerCapabilities.canTakeQuiz"
      />

      <div class="learning-grid">
        <ChapterDirectory
          :chapters="detail.chapters"
          :selected-video-id="currentVideoId"
          @select="switchVideo($event)"
        />
        <aside class="assist-slot" aria-label="学习辅助">
          <slot name="learning-assist" :course-id="courseId" :course-title="detail.course.title" :sensitivity="detail.course.sensitivity">
            <LearningAssistPanel :course-id="courseId" />
          </slot>
          <div v-if="detail.course.sensitivity === 'NORMAL'" class="ai-question-entry">
            <el-button type="primary" plain aria-haspopup="dialog" @click="aiDrawerOpen = true">实时 AI 问答</el-button>
            <p class="muted">问答仅基于当前课程，不影响视频播放和进度保存。</p>
          </div>
        </aside>
      </div>

      <AiQuestionDrawer
        v-if="detail.course.sensitivity === 'NORMAL'"
        v-model="aiDrawerOpen"
        :course-id="courseId"
        :course-title="detail.course.title"
      />

      <section class="sync-slot" aria-label="进度同步">
        <slot name="progress-sync" :context="syncContext" @ready="registerBridge">
          <ProgressSyncHost @ready="registerBridge">
            <template #default="sync">
              <p class="muted" role="status" aria-live="polite">{{ sync.message }}</p>
              <span class="muted">待同步事件：{{ sync.pendingCount }}</span>
              <el-button v-if="sync.status === 'FAILED' || sync.status === 'PENDING'" :loading="sync.status === 'SAVING'" @click="sync.retry">重试同步</el-button>
            </template>
          </ProgressSyncHost>
        </slot>
      </section>
    </template>
  </main>
</template>

<style scoped>
.learning-page { display: grid; gap: 18px; max-width: 1440px; margin: 0 auto; padding: 24px 18px; }
.learning-header, .video-heading { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
.learning-header h1, .video-heading h2 { margin: 0; }
.muted, .status { margin: 4px 0 0; color: #6b7280; font-size: 13px; }
.learning-count { padding: 10px 14px; border-radius: 8px; background: #ecf5ff; color: #1d4ed8; }
.video-section { display: grid; gap: 12px; }
.learning-grid { display: grid; grid-template-columns: minmax(260px, 0.8fr) minmax(0, 2fr); gap: 18px; }
.assist-slot, .sync-slot { min-width: 0; }
.ai-question-entry { display: grid; justify-items: start; gap: 6px; margin-top: 14px; padding-top: 14px; border-top: 1px solid #e5e7eb; }
.sync-slot { padding: 14px; border: 1px dashed #d1d5db; border-radius: 8px; }
.error { color: #b91c1c; }
@media (max-width: 860px) { .learning-grid { grid-template-columns: 1fr; } .learning-header, .video-heading { align-items: flex-start; flex-direction: column; } }
</style>
