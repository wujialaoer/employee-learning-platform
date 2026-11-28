import { onBeforeUnmount, onMounted, ref, watch, type ComputedRef } from 'vue'
import { useRouter } from 'vue-router'

import { ApiError, apiClient, setCsrfToken } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'
import type { CurrentUserData } from '@/stores/user'
import { isSessionLost } from '@/api/auth/auth'
import { loginLocation } from '@/api/auth/redirect'
import { getVideoProgress } from '@/api/progress'
import type { VideoProgressData } from '@/api/progress-types'
import { createOrResumeLearningSession } from '@/api/learning/session'
import type { LearningSessionData } from '@/api/learning/session'
import { ProgressEventQueue } from '@/services/progressQueue'
import type { QueueItemResult } from '@/services/progressQueue'
import { clearProgressQueue } from '@/storage/progressQueue'
import { useUserStore } from '@/stores/user'

export interface ProgressSnapshot {
  videoId: string
  status: 'NOT_STARTED' | 'IN_PROGRESS' | 'COMPLETED'
  positionSec: number
  nextSequence: number
  completed: boolean
}

export interface ProgressSyncContext {
  courseId: string
  videoId: string
  sessionId: string
  nextSequence: number
  sample: { positionSec: number; watchedDeltaSec: number }
  onProgress: (snapshot: ProgressSnapshot) => void
  onMessage: (message: string) => void
  onSession?: (session: LearningSessionData) => void
}

export type ProgressSyncStatus = 'IDLE' | 'SAVING' | 'SYNCED' | 'PENDING' | 'FAILED'
export type ProgressSaveReason = 'periodic' | 'pause' | 'seek' | 'ended' | 'switch'

function newEventId(): string {
  if (typeof globalThis.crypto?.randomUUID === 'function') return globalThis.crypto.randomUUID()
  return `progress-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

export function useProgressSync(context: ComputedRef<ProgressSyncContext>) {
  const router = useRouter()
  const userStore = useUserStore()
  const status = ref<ProgressSyncStatus>('IDLE')
  const message = ref('进度已就绪')
  const pendingCount = ref(0)
  const queue = ref<ProgressEventQueue | null>(null)
  const nextSequences = ref<Record<string, number>>({})
  const latestSample = ref({ positionSec: 0, watchedDeltaSec: 0 })
  const accumulatedDelta = ref(0)
  const activeVideoId = ref('')
  const activeSessionId = ref('')
  let videoToken = 0
  let saving = false
  let saveRequested = false

  watch(
    () => userStore.user?.id,
    (next, previous) => {
      if (next === previous) return
      if (previous) clearProgressQueue(previous)
      try {
        sessionStorage.removeItem('elp:learning:sessionKey')
      } catch {
        // 无可用存储时无需清理。
      }
      queue.value = null
      pendingCount.value = 0
      nextSequences.value = {}
      accumulatedDelta.value = 0
      saveRequested = false
    },
  )

  function ensureQueue(): ProgressEventQueue {
    const userId = userStore.user?.id
    if (!userId) throw new ApiError('登录状态已失效', 'UNAUTHENTICATED')
    if (!queue.value) queue.value = new ProgressEventQueue(userId)
    pendingCount.value = queue.value.pendingCount()
    return queue.value
  }

  function report(sample: { positionSec: number; watchedDeltaSec: number }): void {
    latestSample.value = {
      positionSec: Math.max(sample.positionSec, 0),
      watchedDeltaSec: Math.max(sample.watchedDeltaSec, 0),
    }
    const current = context.value
    if (queue.value?.pendingFor(current.courseId, current.videoId)) {
      queue.value.defer(current.courseId, current.videoId, latestSample.value)
    } else {
      accumulatedDelta.value += latestSample.value.watchedDeltaSec
    }
  }

  function applyResult(videoId: string, result: QueueItemResult | undefined): void {
    if (!result) return
    if (result.ok && result.data) {
      const data = result.data
      nextSequences.value = { ...nextSequences.value, [videoId]: data.nextSequence }
      if (videoId === context.value.videoId) {
        context.value.onProgress({
          videoId,
          status: data.status,
          positionSec: data.positionSec,
          nextSequence: data.nextSequence,
          completed: data.completed,
        })
      }
      status.value = 'SYNCED'
      message.value = data.processingResult === 'STALE' ? '进度已确认，过期事件未重复累计。' : '进度已同步'
      return
    }
    status.value = 'PENDING'
    if (isSessionLost(result.error)) {
      userStore.clearSession()
      void router.replace(loginLocation(`/courses/${context.value.courseId}/learn`))
      message.value = '登录状态已失效，请重新登录。'
    } else if (result.error instanceof ApiError && result.error.code === 'SEQUENCE_CONFLICT') {
      message.value = '进度序号仍冲突，请稍后重试。'
    } else {
      message.value = '进度同步失败，事件已保留；播放可继续。'
    }
  }

  // 模块级函数引用不到闭包内的 userStore（D-045 High-2），必须留在 composable 内部。
  async function refreshSessionCsrf(): Promise<boolean> {
    const response = await apiClient.get<ApiEnvelope<CurrentUserData>>('/users/me')
    const data = response.data?.data
    if (!data || typeof data.csrfToken !== 'string' || !data.csrfToken) return false
    setCsrfToken(data.csrfToken)
    if (userStore.user) {
      userStore.setSession({
        user: userStore.user,
        csrfToken: data.csrfToken,
        sessionExpiresAt: data.sessionExpiresAt,
      })
    }
    return true
  }

  async function flushResults(eventId: string | undefined, videoId: string): Promise<void> {
    const activeQueue = ensureQueue()
    const results = await activeQueue.flush({
      resumeSession: async (courseId) => {
        const session = await createOrResumeLearningSession(courseId, context.value.videoId)
        activeSessionId.value = session.sessionId
        context.value.onSession?.(session)
        return session
      },
      refreshCsrf: refreshSessionCsrf,
    })
    pendingCount.value = activeQueue.pendingCount()
    if (eventId) {
      for (const result of results.values()) {
        if (result.videoId === videoId) applyResult(videoId, result)
      }
    } else {
      for (const result of results.values()) {
        applyResult(result.videoId, result)
      }
    }
  }

  async function setVideo(videoId: string): Promise<void> {
    const token = ++videoToken
    activeVideoId.value = videoId
    latestSample.value = { positionSec: 0, watchedDeltaSec: 0 }
    accumulatedDelta.value = 0
    try {
      const session = await createOrResumeLearningSession(context.value.courseId, videoId)
      if (token !== videoToken) return
      activeSessionId.value = session.sessionId
      context.value.onSession?.(session)
      const progress = await getVideoProgress(context.value.courseId, videoId)
      if (token !== videoToken) return
      nextSequences.value = { ...nextSequences.value, [videoId]: progress.nextSequence }
      latestSample.value = { positionSec: progress.positionSec, watchedDeltaSec: 0 }
      context.value.onProgress(toSnapshot(progress))
      message.value = '进度已恢复'
      status.value = 'IDLE'
      await retry()
    } catch (error) {
      if (token !== videoToken) return
      status.value = 'FAILED'
      message.value = error instanceof Error ? `进度恢复失败：${error.message}` : '进度恢复失败'
    }
  }

  async function save(_reason: ProgressSaveReason): Promise<void> {
    if (saving) {
      saveRequested = true
      return
    }
    const current = context.value
    if (!current.videoId || !current.sessionId) return
    saving = true
    status.value = 'SAVING'
    message.value = '正在同步进度'
    try {
      const progressQueue = ensureQueue()
      const pending = progressQueue.pendingFor(current.courseId, current.videoId)
      const eventId = pending?.payload.eventId ?? newEventId()
      if (!pending) {
        const sequence = nextSequences.value[current.videoId] ?? current.nextSequence
        progressQueue.enqueue({
          courseId: current.courseId,
          videoId: current.videoId,
          queuedAt: new Date().toISOString(),
          payload: {
            sessionId: activeSessionId.value || current.sessionId,
            eventId,
            sequence,
            positionSec: latestSample.value.positionSec,
            watchedDeltaSec: accumulatedDelta.value,
            clientOccurredAt: new Date().toISOString(),
          },
        })
        accumulatedDelta.value = 0
      }
      pendingCount.value = progressQueue.pendingCount()
      await flushResults(eventId, current.videoId)
    } catch (error) {
      status.value = 'PENDING'
      message.value = error instanceof Error ? `进度已保留：${error.message}` : '进度已保留，播放可继续。'
    } finally {
      saving = false
      context.value.onMessage?.(message.value)
      if (saveRequested) {
        saveRequested = false
        void save('periodic')
      }
    }
  }

  async function retry(): Promise<void> {
    if (saving) {
      saveRequested = true
      return
    }
    saving = true
    status.value = 'SAVING'
    try {
      await flushResults(undefined, context.value.videoId)
    } catch (error) {
      status.value = 'PENDING'
      message.value = error instanceof Error ? `进度同步失败：${error.message}` : '进度同步失败，事件已保留。'
    } finally {
      saving = false
      context.value.onMessage?.(message.value)
    }
  }

  function onOnline(): void {
    void retry()
  }

  onMounted(() => {
    window.addEventListener('online', onOnline)
    if (navigator.onLine !== false) void retry()
  })
  onBeforeUnmount(() => {
    videoToken += 1
    window.removeEventListener('online', onOnline)
  })

  return {
    status,
    message,
    pendingCount,
    report,
    save,
    setVideo,
    retry,
  }
}

function toSnapshot(progress: VideoProgressData): ProgressSnapshot {
  return {
    videoId: progress.videoId,
    status: progress.status,
    positionSec: progress.positionSec,
    nextSequence: progress.nextSequence,
    completed: progress.completed,
  }
}
