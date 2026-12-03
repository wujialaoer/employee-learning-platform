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
import CourseComments from '@/components/course/CourseComments.vue'
import CourseRatingPanel from '@/components/course/CourseRatingPanel.vue'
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
const playerRef = ref<InstanceType<typeof VideoPlayer> | null>(null)
const nextSequences = ref<Record<string, number>>({})
const loading = ref(false)
let loadToken = 0
const switching = ref(false)
const playing = ref(false)
const errorMessage = ref('')
const canRetryLoad = ref(false)
const aiDrawerOpen = ref(false)
const activePanel = ref<'directory' | 'assist'>('directory')
const syncMessage = ref('正在准备进度同步……')
const progressBridge = ref<ProgressBridge | null>(null)
const latestSample = ref<PlaybackSample>({ positionSec: 0, watchedDeltaSec: 0 })
let periodicTimer: ReturnType<typeof setInterval> | null = null
let switchToken = 0

const currentVideo = computed(
  () => detail.value?.chapters.flatMap((chapter) => chapter.videos)
    .find((video) => video.id === currentVideoId.value) ?? null,
)
const currentChapter = computed(
  () => detail.value?.chapters.find((chapter) =>
    chapter.videos.some((video) => video.id === currentVideoId.value),
  ) ?? null,
)
const canUseLearningAssist = computed(() => detail.value?.course.sensitivity === 'NORMAL')
const completedCount = computed(
  () => detail.value?.chapters.flatMap((chapter) => chapter.videos)
    .filter((video) => video.status === 'COMPLETED').length ?? 0,
)
const totalCount = computed(
  () => detail.value?.chapters.flatMap((chapter) => chapter.videos).length ?? 0,
)
const durationLabel = computed(() => {
  const seconds = detail.value?.course.totalDurationSec ?? 0
  const minutes = Math.max(Math.round(seconds / 60), 0)
  if (minutes < 60) return `${minutes} 分钟`
  return `${Math.floor(minutes / 60)} 小时 ${minutes % 60} 分钟`
})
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
  const token = ++loadToken
  loading.value = true
  canRetryLoad.value = false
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
    canRetryLoad.value = true
  } finally {
    if (token === loadToken) loading.value = false
  }
}

function retryLoad(): void {
  void loadLearningPage()
}

async function switchVideo(videoId: string, seekSec?: number): Promise<void> {
  if (!detail.value || videoId === currentVideoId.value || switching.value) return
  const token = ++switchToken
  switching.value = true
  playing.value = false
  playerRef.value?.pauseForSwitch()
  try {
    await saveCurrent('switch')
    if (token !== switchToken) return
    const video = allVideos().find((item) => item.id === videoId)
    if (!video) return
    currentVideoId.value = videoId
    initialPosition.value = seekSec ?? (video.status === 'COMPLETED' ? 0 : video.lastPositionSec)
    playerKey.value += 1
    latestSample.value = { positionSec: initialPosition.value, watchedDeltaSec: 0 }
    await progressBridge.value?.setVideo(videoId)
    await router.replace({ query: { ...route.query, video: videoId } })
  } finally {
    if (token === switchToken) switching.value = false
  }
}

async function seekToSource(videoId: string, startSec: number): Promise<void> {
  if (!detail.value || !Number.isFinite(startSec) || startSec < 0) return
  if (videoId === currentVideoId.value) {
    await saveCurrent('seek')
    initialPosition.value = startSec
    playerKey.value += 1
    latestSample.value = { positionSec: startSec, watchedDeltaSec: 0 }
    return
  }
  await switchVideo(videoId, startSec)
}

function continueLastPosition(): void {
  if (!session.value?.playback.resumePositionSec) return
  initialPosition.value = session.value.playback.resumePositionSec
  playerKey.value += 1
  latestSample.value = { positionSec: initialPosition.value, watchedDeltaSec: 0 }
}

function openDetail(): void {
  if (courseId.value) void router.push(`/courses/${courseId.value}`)
}

watch(canUseLearningAssist, (allowed) => {
  if (!allowed) activePanel.value = 'directory'
})

watch(
  () => route.params.courseId,
  () => {
    courseId.value = typeof route.params.courseId === 'string' ? route.params.courseId : ''
    detail.value = null
    session.value = null
    aiDrawerOpen.value = false
    activePanel.value = 'directory'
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
  playerRef.value?.pauseForSwitch()
  void saveCurrent('pause')
})
</script>

<template>
  <main class="page-stack learning-page">
    <header class="page-heading learning-header">
      <div class="page-heading-copy">
        <h1>{{ detail?.course.title ?? '课程学习' }}</h1>
        <p class="muted">{{ detail?.course.lecturer.displayName }} · {{ detail?.course.category.name }}</p>
      </div>
      <div class="page-actions learning-header-actions">
        <div class="learning-count" aria-label="视频完成数量">
          <span>已完成视频</span> <strong>{{ completedCount }} <small>/ {{ totalCount }}</small></strong>
        </div>
        <el-button plain @click="openDetail">课程详情</el-button>
      </div>
    </header>

    <p class="sr-only status" role="status" aria-live="polite">
      {{ loading ? '正在恢复学习会话……' : errorMessage || (switching ? '正在切换视频……' : '学习会话已恢复') }}
    </p>
    <div v-if="errorMessage" class="error-row">
      <p class="error" role="alert">{{ errorMessage }}</p>
      <el-button v-if="canRetryLoad && !loading" plain @click="retryLoad">重试加载</el-button>
    </div>
    <el-skeleton v-if="loading && !detail" :rows="8" animated />

    <template v-else-if="detail && session">
      <section class="player-shell" aria-labelledby="current-video-title">
        <div class="player-column">
          <div class="video-heading">
            <div class="video-heading-copy">
              <span class="chapter-label">{{ currentChapter?.title ?? '当前章节' }}</span>
              <h2 id="current-video-title">{{ currentVideo?.title ?? '未选择视频' }}</h2>
            </div>
            <el-button
              v-if="session.playback.completed && session.playback.resumePositionSec > 0 && initialPosition === 0"
              type="primary"
              plain
              @click="continueLastPosition"
            >继续上次位置（{{ session.playback.resumePositionSec }} 秒）</el-button>
          </div>

          <VideoPlayer
            ref="playerRef"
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

          <div class="player-footnote">
            <span class="save-indicator" :class="{ 'is-saving': playing }" aria-hidden="true"></span>
            <span>{{ playing ? '正在学习，进度将自动保存' : '学习进度已自动保存' }}</span>
            <span class="footnote-separator" aria-hidden="true">·</span>
            <span>连续正向播放才计入有效学习时长</span>
          </div>
        </div>

        <aside class="learning-side-panel" aria-label="课程目录与学习辅助">
          <div
            class="side-panel-tabs"
            :class="{ 'single-tab': !canUseLearningAssist }"
            role="tablist"
            aria-label="学习侧栏"
          >
            <button
              id="learn-tab-directory"
              type="button"
              role="tab"
              aria-controls="learn-panel-directory"
              :aria-selected="activePanel === 'directory' ? 'true' : 'false'"
              :class="{ active: activePanel === 'directory' }"
              @click="activePanel = 'directory'"
            >章节目录</button>
            <button
              v-if="canUseLearningAssist"
              id="learn-tab-assist"
              type="button"
              role="tab"
              aria-controls="learn-panel-assist"
              :aria-selected="activePanel === 'assist' ? 'true' : 'false'"
              :class="{ active: activePanel === 'assist' }"
              @click="activePanel = 'assist'"
            >
              <span class="ai-spark" aria-hidden="true">✦</span>
              AI 学习
            </button>
          </div>

          <div class="side-panel-course">
            <strong>{{ detail.course.title }}</strong>
            <span>已完成视频 {{ completedCount }} / 有效视频 {{ totalCount }}</span>
          </div>

          <div class="side-panel-body">
            <div
              id="learn-panel-directory"
              role="tabpanel"
              aria-labelledby="learn-tab-directory"
              v-show="activePanel === 'directory'"
            >
              <ChapterDirectory
                :chapters="detail.chapters"
                :selected-video-id="currentVideoId"
                variant="dark"
                @select="switchVideo($event)"
              />
            </div>
            <div
              v-if="canUseLearningAssist"
              id="learn-panel-assist"
              v-show="activePanel === 'assist'"
              role="tabpanel"
              aria-labelledby="learn-tab-assist"
              class="assist-panel-slot"
            >
              <slot
                name="learning-assist"
                :course-id="courseId"
                :course-title="detail.course.title"
                :sensitivity="detail.course.sensitivity"
              >
                <LearningAssistPanel
                  :course-id="courseId"
                  variant="dark"
                  @seek="seekToSource"
                />
              </slot>
            </div>
          </div>
        </aside>
      </section>

      <QuizEntryLink
        :course-id="courseId"
        :show="detail.quiz !== null && detail.viewerCapabilities.canTakeQuiz"
      />

      <section class="lesson-content" aria-labelledby="lesson-overview-title">
        <article class="lesson-overview">
          <div class="lesson-title-row">
            <div>
              <p class="eyebrow">当前课程</p>
              <h2 id="lesson-overview-title">{{ detail.course.title }}</h2>
            </div>
            <CourseRatingPanel
              :course-id="detail.course.id"
              :can-rate="detail.viewerCapabilities.canRate"
              compact
            />
          </div>

          <div class="lesson-meta">
            <span>{{ detail.course.category.name }}</span>
            <span>{{ detail.course.videoCount }} 个视频</span>
            <span>{{ durationLabel }}</span>
            <span>{{ detail.course.learnerCount }} 人学习</span>
            <span>讲师：{{ detail.course.lecturer.displayName }}</span>
          </div>

          <p class="lesson-summary">{{ detail.course.summary }}</p>

          <div class="lesson-actions">
            <el-button type="primary" @click="openDetail">查看课程详情</el-button>
          </div>
        </article>

        <div class="lesson-comments">
          <CourseComments
            :course-id="detail.course.id"
            :can-comment="detail.viewerCapabilities.canComment"
            :can-reply-comments="detail.viewerCapabilities.canReplyComments"
            :lecturer-id="detail.course.lecturer.id"
          />
        </div>
      </section>

      <AiQuestionDrawer
        v-if="detail.course.sensitivity === 'NORMAL'"
        v-model="aiDrawerOpen"
        :course-id="courseId"
        :course-title="detail.course.title"
      />

      <button
        v-if="canUseLearningAssist && !aiDrawerOpen"
        type="button"
        class="ai-launcher"
        aria-label="打开实时 AI 问答"
        aria-haspopup="dialog"
        @click="aiDrawerOpen = true"
      >
        <svg viewBox="0 0 32 32" fill="none" aria-hidden="true">
          <path d="M7 6.5h18A3.5 3.5 0 0 1 28.5 10v10a3.5 3.5 0 0 1-3.5 3.5H15l-6.5 5v-5H7A3.5 3.5 0 0 1 3.5 20V10A3.5 3.5 0 0 1 7 6.5Z" fill="currentColor" />
          <path d="M10 13h12M10 18h8" stroke="#fff" stroke-width="2.2" stroke-linecap="round" />
        </svg>
        <span class="sr-only">问问 AI</span>
      </button>

      <section class="sync-slot" aria-label="进度同步">
        <slot name="progress-sync" :context="syncContext" @ready="registerBridge">
          <ProgressSyncHost @ready="registerBridge">
            <template #default="sync">
              <div class="sync-copy">
                <strong>学习进度同步</strong>
                <span class="muted" role="status" aria-live="polite">{{ sync.message }}</span>
                <span class="muted">待同步事件：{{ sync.pendingCount }}</span>
              </div>
              <el-button
                v-if="sync.pendingCount > 0 || sync.status === 'FAILED' || sync.status === 'PENDING'"
                :loading="sync.status === 'SAVING'"
                @click="sync.retry"
              >重试同步</el-button>
            </template>
          </ProgressSyncHost>
        </slot>
      </section>
    </template>
  </main>
</template>

<style scoped>
.learning-page {
  min-width: 0;
}

.learning-header {
  align-items: flex-end;
}

.eyebrow {
  margin: 0 0 7px;
  color: var(--elp-primary, #2563eb);
  font-size: 10px;
  font-weight: 750;
  letter-spacing: 0.2em;
}

.muted {
  margin: 7px 0 0;
  color: var(--elp-muted, #64748b);
  font-size: 13px;
}

.learning-header-actions {
  display: flex;
  align-items: center;
  gap: 14px;
  flex: 0 0 auto;
}

.learning-count {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 15px;
  border: 1px solid #dbeafe;
  border-radius: 12px;
  background: #eff6ff;
  color: var(--elp-primary-dark, #1d4ed8);
}

.learning-count span {
  font-size: 11px;
}

.learning-count strong {
  font-size: 18px;
}

.learning-count small {
  color: #60a5fa;
  font-size: 12px;
  font-weight: 500;
}

.player-shell {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 372px;
  gap: 16px;
  padding: 14px;
  overflow: hidden;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: var(--elp-radius, 16px);
  background: var(--elp-surface-soft, #f8fafc);
  box-shadow: var(--elp-shadow-soft, 0 4px 16px rgb(15 23 42 / 5%));
}

.player-column {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.video-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  min-height: 54px;
  padding: 0 4px 12px;
}

.video-heading-copy {
  min-width: 0;
}

.chapter-label {
  display: block;
  margin-bottom: 3px;
  overflow: hidden;
  color: #64748b;
  font-size: 11px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.video-heading h2 {
  margin: 0;
  overflow: hidden;
  color: #0f172a;
  font-size: 17px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.player-column :deep(.learning-player) {
  flex: 1 0 auto;
}

.player-column :deep(.learning-player video) {
  min-height: 390px;
  aspect-ratio: 16 / 9;
  border-radius: 13px;
  box-shadow: 0 16px 30px rgb(2 6 23 / 24%);
}

.player-column :deep(.help) {
  margin-top: 8px;
  color: #64748b;
  font-size: 11px;
}

.player-footnote {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 12px 4px 0;
  color: #64748b;
  font-size: 11px;
}

.save-indicator {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--elp-success, #059669);
}

.save-indicator.is-saving {
  background: var(--elp-primary, #2563eb);
  box-shadow: 0 0 0 4px rgb(37 99 235 / 10%);
}

.footnote-separator {
  color: #cbd5e1;
}

.learning-side-panel {
  display: flex;
  flex-direction: column;
  min-width: 0;
  max-height: 620px;
  overflow: hidden;
  border: 1px solid rgb(148 163 184 / 14%);
  border-radius: 15px;
  background: linear-gradient(180deg, #111c35, #0b1428);
  color: #e2e8f0;
  box-shadow: 0 18px 34px rgb(2 6 23 / 24%);
}

.side-panel-tabs {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
  padding: 14px 14px 0;
}

.side-panel-tabs.single-tab {
  grid-template-columns: 1fr;
}

.side-panel-tabs button {
  border: 0;
  background: transparent;
  color: inherit;
  cursor: pointer;
}

.side-panel-tabs button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  height: 40px;
  border-radius: 10px;
  color: #94a3b8;
  font-size: 13px;
  font-weight: 600;
}

.side-panel-tabs button:hover {
  background: rgb(255 255 255 / 5%);
  color: #e2e8f0;
}

.side-panel-tabs button.active {
  background: rgb(37 99 235 / 24%);
  color: #bfdbfe;
  box-shadow: inset 0 0 0 1px rgb(96 165 250 / 20%);
}

.ai-spark {
  color: #60a5fa;
}

.side-panel-course {
  display: grid;
  gap: 5px;
  margin: 14px;
  padding: 13px 14px;
  border: 1px solid rgb(148 163 184 / 12%);
  border-radius: 10px;
  background: rgb(255 255 255 / 4%);
}

.side-panel-course strong {
  overflow: hidden;
  color: #f8fafc;
  font-size: 13px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.side-panel-course span {
  color: #94a3b8;
  font-size: 11px;
}

.side-panel-body {
  flex: 1 1 auto;
  min-height: 0;
  padding: 0 14px 14px;
  overflow-y: auto;
  scrollbar-color: #334155 transparent;
  scrollbar-width: thin;
}

.ai-launcher {
  position: fixed;
  right: 28px;
  bottom: 28px;
  z-index: 45;
  display: grid;
  width: 60px;
  height: 60px;
  padding: 0;
  place-items: center;
  border: 0;
  border-radius: 50%;
  background: linear-gradient(145deg, #f05252, #dc2626);
  color: #fff;
  box-shadow: 0 16px 32px rgb(220 38 38 / 30%);
  cursor: pointer;
  transition: transform 0.2s, box-shadow 0.2s;
}

.ai-launcher:hover {
  transform: translateY(-2px);
  box-shadow: 0 20px 38px rgb(220 38 38 / 36%);
}

.ai-launcher:focus-visible {
  outline: 4px solid rgb(239 68 68 / 24%);
  outline-offset: 3px;
}

.ai-launcher svg {
  width: 30px;
  height: 30px;
}

.assist-panel-slot {
  min-width: 0;
}

.lesson-content {
  display: grid;
  gap: 0;
  overflow: hidden;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 18px;
  background: #fff;
  box-shadow: var(--elp-shadow-soft, 0 4px 16px rgb(15 23 42 / 5%));
}

.lesson-overview {
  padding: 26px 28px;
}

.lesson-title-row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 24px;
}

.lesson-title-row h2 {
  margin: 0;
  color: #0f172a;
  font-size: 23px;
  line-height: 1.45;
}

.lesson-title-row :deep(.rating-panel) {
  flex: 0 1 420px;
  min-width: min(100%, 420px);
}

.lesson-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 18px;
  margin-top: 13px;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
}

.lesson-meta span {
  position: relative;
}

.lesson-meta span + span::before {
  position: absolute;
  top: 50%;
  left: -10px;
  width: 2px;
  height: 2px;
  border-radius: 50%;
  background: #cbd5e1;
  content: '';
}

.lesson-summary {
  margin: 18px 0 0;
  color: #475569;
  font-size: 14px;
  line-height: 1.85;
  white-space: pre-wrap;
}

.lesson-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 20px;
}

.lesson-comments {
  padding: 24px 28px 28px;
  border-top: 1px solid #edf1f6;
}

.sync-slot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 14px 18px;
  border: 1px solid var(--elp-border, #e5eaf2);
  border-radius: 13px;
  background: #fff;
}

.sync-copy {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 16px;
}

.sync-copy strong {
  color: #334155;
  font-size: 12px;
}

.sync-copy .muted {
  margin: 0;
  font-size: 11px;
}

.error-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.error {
  margin: 0;
  color: var(--elp-danger, #dc2626);
  font-size: 13px;
}

@media (max-width: 1120px) {
  .player-shell {
    grid-template-columns: minmax(0, 1fr) 330px;
  }

  .player-column :deep(.learning-player video) {
    min-height: 330px;
  }
}

@media (max-width: 900px) {
  .player-shell {
    grid-template-columns: 1fr;
  }

  .learning-side-panel {
    max-height: 520px;
  }

  .learning-header {
    align-items: flex-start;
    flex-direction: column;
  }

  .learning-header-actions {
    width: 100%;
    justify-content: space-between;
  }
}

@media (max-width: 640px) {
  .learning-header-actions {
    align-items: stretch;
    flex-direction: column;
  }

  .learning-count {
    justify-content: space-between;
  }

  .player-shell {
    padding: 10px;
    border-radius: 16px;
  }

  .video-heading {
    align-items: flex-start;
    flex-direction: column;
    padding: 6px 4px 12px;
  }

  .player-column :deep(.learning-player video) {
    min-height: 220px;
  }

  .player-footnote {
    flex-wrap: wrap;
  }

  .lesson-overview,
  .lesson-comments {
    padding: 20px;
  }

  .lesson-title-row {
    align-items: stretch;
    flex-direction: column;
    gap: 12px;
  }

  .sync-slot {
    align-items: flex-start;
    flex-direction: column;
  }

  .ai-launcher {
    right: 16px;
    bottom: 16px;
    width: 54px;
    height: 54px;
  }
}
</style>
