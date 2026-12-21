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

// 学习进度同步条：状态胶囊配色（文案来自同步器，不在此改写）
type SyncTagType = 'ok' | 'run' | 'err' | 'info'

function syncPillClass(status: string): string {
  const classes: Record<string, SyncTagType> = {
    SYNCED: 'ok',
    SAVING: 'run',
    PENDING: 'run',
    FAILED: 'err',
  }
  return classes[status] ?? 'info'
}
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
  onReady: registerBridge,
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
    await progressBridge.value?.setVideo(currentVideoId.value)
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
  <main class="learning-page">
    <!-- 设计稿 07-课程播放学习页：左栏 = 视频标题行 + 播放器 + 测验条 + 当前课程（含评分）+ 评论区；
         右栏 = 同一组 Tab 的「章节目录 / AI 学习」；底部 = 学习进度同步条；右下角 = 实时 AI 问答入口 -->
    <header class="page-heading sr-only">
      <div class="page-heading-copy">
        <h1>{{ detail?.course.title ?? '课程学习' }}</h1>
      </div>
    </header>

    <p class="sr-only status" role="status" aria-live="polite">
      {{ loading ? '正在恢复学习会话……' : errorMessage || (switching ? '正在切换视频……' : '学习会话已恢复') }}
    </p>
    <div v-if="errorMessage" class="ui-note err error-row">
      <p class="error" role="alert">{{ errorMessage }}</p>
      <el-button v-if="canRetryLoad && !loading" plain @click="retryLoad">重试加载</el-button>
    </div>
    <el-skeleton v-if="loading && !detail" :rows="8" animated />

    <div v-else-if="detail && session" class="ui-cols learn-layout">
      <div class="ui-stack learn-main">
        <section class="player-shell learn-stage" aria-labelledby="current-video-title">
          <p class="ui-hint chapter-hint">{{ currentChapter?.title ?? '当前章节' }}</p>
          <div class="video-heading">
            <h2 id="current-video-title">{{ currentVideo?.title ?? '未选择视频' }}</h2>
            <span class="ui-sp"></span>
            <el-tag size="small" class="learning-count" aria-label="视频完成数量">
              已完成视频 {{ completedCount }} / 有效视频 {{ totalCount }}
            </el-tag>
            <el-button size="small" @click="openDetail">课程详情</el-button>
          </div>

          <el-button
            v-if="session.playback.completed && session.playback.resumePositionSec > 0 && initialPosition === 0"
            class="continue-note"
            plain
            @click="continueLastPosition"
          >继续上次位置（{{ session.playback.resumePositionSec }} 秒）</el-button>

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

          <p class="ui-hint player-footnote">
            <span class="save-indicator" :class="{ 'is-saving': playing }" aria-hidden="true"></span>
            <span>{{ playing ? '正在学习，进度将自动保存' : '学习进度已自动保存' }}；连续正向播放才计入有效学习时长</span>
          </p>
        </section>

        <QuizEntryLink
          class="learn-quiz"
          :course-id="courseId"
          :show="detail.quiz !== null && detail.viewerCapabilities.canTakeQuiz"
        />

        <section class="ui-card learn-course" aria-labelledby="lesson-overview-title">
          <div class="ui-card-h">
            <h2 id="lesson-overview-title">当前课程</h2>
            <el-button link type="primary" @click="openDetail">查看课程详情</el-button>
          </div>
          <div class="ui-card-b">
            <dl class="ui-desc two lesson-meta">
              <dt>分类</dt>
              <dd>{{ detail.course.category.name }}</dd>
              <dt>视频数</dt>
              <dd>{{ detail.course.videoCount }}</dd>
              <dt>时长</dt>
              <dd>{{ durationLabel }}</dd>
              <dt>学习人数</dt>
              <dd>{{ detail.course.learnerCount }}</dd>
              <dt>讲师</dt>
              <dd>{{ detail.course.lecturer.displayName }}</dd>
              <dt>已完成视频</dt>
              <dd>{{ completedCount }} / 有效视频 {{ totalCount }}</dd>
            </dl>
            <p class="lesson-summary">{{ detail.course.summary }}</p>

            <CourseRatingPanel
              class="learn-rating"
              :course-id="detail.course.id"
              :can-rate="detail.viewerCapabilities.canRate"
              compact
            />
          </div>
        </section>

        <section class="ui-card learn-comments" aria-label="课程评论区">
          <CourseComments
            :course-id="detail.course.id"
            :current-display-name="userStore.user?.displayName"
            :can-comment="detail.viewerCapabilities.canComment"
            :can-reply-comments="detail.viewerCapabilities.canReplyComments"
            :lecturer-id="detail.course.lecturer.id"
          />
        </section>
      </div>

      <aside class="ui-stack learning-side-panel" aria-label="课程目录与学习辅助">
        <section class="ui-card side-card">
          <div
            class="ui-tabs rail side-panel-tabs"
            :class="{ 'single-tab': !canUseLearningAssist }"
            role="tablist"
            aria-label="学习侧栏"
          >
            <button
              id="learn-tab-directory"
              type="button"
              class="ui-tb"
              :class="{ on: activePanel === 'directory' }"
              role="tab"
              aria-controls="learn-panel-directory"
              :aria-selected="activePanel === 'directory' ? 'true' : 'false'"
              @click="activePanel = 'directory'"
            >章节目录</button>
            <button
              v-if="canUseLearningAssist"
              id="learn-tab-assist"
              type="button"
              class="ui-tb"
              :class="{ on: activePanel === 'assist' }"
              role="tab"
              aria-controls="learn-panel-assist"
              :aria-selected="activePanel === 'assist' ? 'true' : 'false'"
              @click="activePanel = 'assist'"
            >AI 学习</button>
          </div>

          <div class="side-panel-body">
            <div
              id="learn-panel-directory"
              v-show="activePanel === 'directory'"
              role="tabpanel"
              aria-labelledby="learn-tab-directory"
            >
              <ChapterDirectory
                :chapters="detail.chapters"
                :selected-video-id="currentVideoId"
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
                  @seek="seekToSource"
                />
              </slot>
            </div>
          </div>
        </section>
      </aside>
    </div>

    <AiQuestionDrawer
      v-if="detail && session && detail.course.sensitivity === 'NORMAL'"
      v-model="aiDrawerOpen"
      :course-id="courseId"
      :course-title="detail.course.title"
    />

    <button
      v-if="detail && session && canUseLearningAssist && !aiDrawerOpen"
      type="button"
      class="ai-launcher ui-fab"
      aria-label="打开实时 AI 问答"
      aria-haspopup="dialog"
      @click="aiDrawerOpen = true"
    >
      <span aria-hidden="true">AI</span>
    </button>

    <section class="ui-card sync-slot" aria-label="进度同步">
      <slot name="progress-sync" v-bind="syncContext">
        <ProgressSyncHost @ready="registerBridge">
          <template #default="sync">
            <div class="sync-bar">
              <strong>学习进度同步</strong>
              <span class="ui-pill" :class="syncPillClass(sync.status)" role="status" aria-live="polite">{{ sync.message }}</span>
              <span class="ui-meta">待同步事件：{{ sync.pendingCount }}</span>
              <span class="ui-sp"></span>
              <el-button
                v-if="sync.pendingCount > 0 || sync.status === 'FAILED' || sync.status === 'PENDING'"
                size="small"
                :loading="sync.status === 'SAVING'"
                @click="sync.retry"
              >重试同步</el-button>
            </div>
          </template>
        </ProgressSyncHost>
      </slot>
    </section>
  </main>
</template>

<style scoped>
/* 设计稿 07-课程播放学习页：两栏（主栏 + 372px 侧栏）、底部同步条 */
.learning-page {
  min-width: 0;
}

.learning-page > * + * {
  margin-top: 16px;
}

.error-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.error-row .error {
  margin: 0;
  white-space: pre-wrap;
}

.learn-layout {
  grid-template-columns: minmax(0, 1fr) 372px;
}

.learn-main > * + * {
  margin-top: 16px;
}

/* 视频区：章节提示 + 标题行（完成数 + 课程详情）+ 播放器 + 保存提示 */
.player-shell {
  min-width: 0;
}

.chapter-hint {
  margin: 0 0 6px;
}

.video-heading {
  display: flex;
  align-items: center;
  gap: 12px;
}

.video-heading h2 {
  min-width: 0;
  margin: 0;
  color: var(--elp-heading);
  font-size: 17px;
  font-weight: 600;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.video-heading .el-button + .el-button,
.video-heading .el-tag + .el-button {
  margin-left: 0;
}

.continue-note {
  margin-top: 12px;
}

.player-shell :deep(.learning-player) {
  margin-top: 12px;
}

.player-footnote {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 8px 0 0;
}

.save-indicator {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--elp-success);
}

.save-indicator.is-saving {
  background: var(--elp-primary);
  animation: save-pulse 1.2s ease-in-out infinite;
}

/* 当前课程卡：事实 + 简介 + 评分 */
.lesson-meta {
  margin-top: 0;
}

.lesson-summary {
  margin: 14px 0 0;
  color: var(--elp-text-secondary);
  font-size: 13px;
  line-height: 1.7;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.learn-rating {
  display: block;
  padding-top: 14px;
  margin-top: 14px;
  border-top: 1px solid var(--elp-hairline);
}

/* 侧栏：同一组 Tab（章节目录 / AI 学习） */
.learning-side-panel {
  min-width: 0;
}

.side-card {
  overflow: hidden;
}

/* 学习进度同步条 */
.sync-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 20px;
}

.sync-bar strong {
  color: var(--elp-heading);
  font-size: 13px;
  white-space: nowrap;
}

.sync-bar .ui-hint {
  margin: 0;
}

/* 右下角实时 AI 问答入口 */
.ai-launcher {
  font-weight: 700;
  letter-spacing: 0.04em;
}

.ai-launcher:focus-visible {
  outline: 3px solid var(--elp-primary);
  outline-offset: 3px;
}

@keyframes save-pulse {
  0%,
  100% {
    opacity: 1;
  }

  50% {
    opacity: 0.35;
  }
}

@media (max-width: 1120px) {
  .learn-layout {
    grid-template-columns: minmax(0, 1fr);
  }

  .video-heading {
    flex-wrap: wrap;
  }
}

@media (max-width: 640px) {
  .sync-bar {
    flex-wrap: wrap;
  }
}

@media (prefers-reduced-motion: reduce) {
  .save-indicator.is-saving {
    animation: none;
  }
}
</style>
