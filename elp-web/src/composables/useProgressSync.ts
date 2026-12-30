import { onBeforeUnmount, onMounted, ref, shallowRef, watch, type ComputedRef } from 'vue'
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

interface PlaybackSample {
  positionSec: number
  watchedDeltaSec: number
}

function newEventId(): string {
  if (typeof globalThis.crypto?.randomUUID === 'function') return globalThis.crypto.randomUUID()
  return `progress-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

function cleanSample(sample: PlaybackSample): PlaybackSample {
  return {
    positionSec: Number.isFinite(sample.positionSec) ? Math.max(sample.positionSec, 0) : 0,
    watchedDeltaSec: Number.isFinite(sample.watchedDeltaSec)
      ? Math.max(sample.watchedDeltaSec, 0)
      : 0,
  }
}

function failureMessage(error: unknown): string {
  if (isSessionLost(error)) return '登录状态已失效，请重新登录。'
  if (error instanceof ApiError && error.code === 'SEQUENCE_CONFLICT') {
    return '进度序号仍冲突，事件已保留；请稍后重试。'
  }
  if (error instanceof Error) return `进度同步失败，事件已保留：${error.message}`
  return '进度同步失败，事件已保留；播放可继续。'
}

export function useProgressSync(context: ComputedRef<ProgressSyncContext>) {
  const router = useRouter()
  const userStore = useUserStore()
  const status = ref<ProgressSyncStatus>('IDLE')
  const message = ref('进度已就绪')
  const pendingCount = ref(0)
  const queue = shallowRef<ProgressEventQueue | null>(null)
  const nextSequences = ref<Record<string, number>>({})
  const progressVersions = ref<Record<string, number>>({})
  const sampleVersions = ref<Record<string, number>>({})
  const latestSample = ref<PlaybackSample>({ positionSec: 0, watchedDeltaSec: 0 })
  const latestSampleVideoId = ref('')
  const accumulatedDelta = ref(0)
  const activeVideoId = ref('')
  const activeSessionId = ref('')
  const videoReady = new Map<string, Promise<void>>()
  let videoToken = 0
  let userGeneration = 0
  let unsavedSample = false
  let saveChain: Promise<void> = Promise.resolve()

  watch(
    () => userStore.user?.id,
    (next, previous) => {
      if (next === previous) return
      userGeneration += 1
      videoToken += 1
      if (previous) clearProgressQueue(previous)
      try {
        sessionStorage.removeItem('elp:learning:sessionKey')
      } catch {
        // 无可用存储时无需清理。
      }
      queue.value = null
      pendingCount.value = 0
      nextSequences.value = {}
      progressVersions.value = {}
      sampleVersions.value = {}
      latestSample.value = { positionSec: 0, watchedDeltaSec: 0 }
      latestSampleVideoId.value = ''
      accumulatedDelta.value = 0
      activeVideoId.value = ''
      activeSessionId.value = ''
      unsavedSample = false
      saveChain = Promise.resolve()
      videoReady.clear()
      status.value = 'IDLE'
      message.value = '进度已就绪'
    },
  )

  function ensureQueue(): ProgressEventQueue {
    const userId = userStore.user?.id
    if (!userId) throw new ApiError('登录状态已失效', 'UNAUTHENTICATED')
    if (!queue.value) queue.value = new ProgressEventQueue(userId)
    pendingCount.value = queue.value.pendingCount()
    return queue.value
  }

  function report(sample: PlaybackSample): void {
    const current = context.value
    if (!current.videoId) return
    const nextSample = cleanSample(sample)
    sampleVersions.value = {
      ...sampleVersions.value,
      [current.videoId]: (sampleVersions.value[current.videoId] ?? 0) + 1,
    }

    if (latestSampleVideoId.value !== current.videoId) {
      latestSampleVideoId.value = current.videoId
      latestSample.value = nextSample
      accumulatedDelta.value = nextSample.watchedDeltaSec
      unsavedSample = true
      return
    }

    const progressQueue = queue.value
    if (progressQueue?.pendingFor(current.courseId, current.videoId)) {
      progressQueue.defer(current.courseId, current.videoId, nextSample)
      pendingCount.value = progressQueue.pendingCount()
      latestSample.value = nextSample
      unsavedSample = false
      return
    }

    const previous = latestSample.value
    if (
      nextSample.positionSec + 0.001 < previous.positionSec
      && accumulatedDelta.value > 0
    ) {
      // A rewind must not erase the valid watch time accumulated before the seek.
      // Queue the old position first, then let the queue append the rewind baseline.
      const progressQueueWithSplit = ensureQueue()
      const sequence = nextSequences.value[current.videoId] ?? current.nextSequence
      progressQueueWithSplit.enqueue({
        courseId: current.courseId,
        videoId: current.videoId,
        queuedAt: new Date().toISOString(),
        payload: {
          sessionId: activeSessionId.value || current.sessionId,
          eventId: newEventId(),
          sequence,
          positionSec: previous.positionSec,
          watchedDeltaSec: accumulatedDelta.value,
          clientOccurredAt: new Date().toISOString(),
        },
      })
      accumulatedDelta.value = 0
      progressQueueWithSplit.defer(current.courseId, current.videoId, nextSample)
      pendingCount.value = progressQueueWithSplit.pendingCount()
      latestSample.value = nextSample
      unsavedSample = false
      return
    }

    latestSample.value = nextSample
    accumulatedDelta.value += nextSample.watchedDeltaSec
    unsavedSample = true
  }

  function applyResult(
    videoId: string,
    result: QueueItemResult | undefined,
  ): { ok: boolean; message: string; sessionLost: boolean } {
    if (!result) return { ok: true, message: '', sessionLost: false }
    if (result.ok && result.data) {
      const data = result.data
      nextSequences.value = {
        ...nextSequences.value,
        [videoId]: Math.max(nextSequences.value[videoId] ?? 0, data.nextSequence),
      }
      const knownVersion = progressVersions.value[videoId] ?? -1
      if (data.progressVersion >= knownVersion) {
        progressVersions.value = {
          ...progressVersions.value,
          [videoId]: data.progressVersion,
        }
        if (videoId === context.value.videoId) {
          context.value.onProgress({
            videoId,
            status: data.status,
            positionSec: latestSampleVideoId.value === videoId
              ? latestSample.value.positionSec
              : data.positionSec,
            nextSequence: data.nextSequence,
            completed: data.completed,
          })
        }
      }
      return {
        ok: true,
        message: data.processingResult === 'STALE'
          ? '进度已确认，过期事件未重复累计。'
          : '进度已同步',
        sessionLost: false,
      }
    }
    return {
      ok: false,
      message: failureMessage(result.error),
      sessionLost: isSessionLost(result.error),
    }
  }

  // 模块级函数引用不到闭包内的 userStore（D-045 High-2），必须留在 composable 内部。
  async function refreshSessionCsrf(): Promise<boolean> {
    const response = await apiClient.get<ApiEnvelope<CurrentUserData>>('/users/me')
    const data = response.data?.data
    if (!data || typeof data.csrfToken !== 'string' || !data.csrfToken) return false
    // 退出登录与刷新可能交错：无用户时不得把旧会话 Token 写回内存。
    if (!userStore.user) return false
    setCsrfToken(data.csrfToken)
    userStore.setSession({
      user: userStore.user,
      csrfToken: data.csrfToken,
      sessionExpiresAt: data.sessionExpiresAt,
    })
    return true
  }

  async function flushResults(): Promise<void> {
    const generation = userGeneration
    const courseId = context.value.courseId
    const activeQueue = ensureQueue()
    const results = await activeQueue.flush({
      resumeSession: async (resumeCourseId, videoId) => {
        const session = await createOrResumeLearningSession(resumeCourseId, videoId)
        if (
          generation === userGeneration
          && resumeCourseId === context.value.courseId
          && videoId === context.value.videoId
        ) {
          activeSessionId.value = session.sessionId
          context.value.onSession?.(session)
        }
        return session
      },
      refreshCsrf: refreshSessionCsrf,
    })
    if (generation !== userGeneration) return

    pendingCount.value = activeQueue.pendingCount()
    let failedMessage = ''
    let successMessage = ''
    let sessionLost = false
    for (const result of results.values()) {
      const outcome = applyResult(result.videoId, result)
      if (!outcome.ok) {
        if (!failedMessage) failedMessage = outcome.message
        sessionLost = sessionLost || outcome.sessionLost
      } else if (outcome.message) {
        successMessage = outcome.message
      }
    }

    if (sessionLost) {
      userStore.clearSession()
      void router.replace(loginLocation(`/courses/${courseId}/learn`))
      message.value = '登录状态已失效，请重新登录。'
    } else if (failedMessage) {
      status.value = 'PENDING'
      message.value = failedMessage
    } else if (results.size > 0) {
      status.value = 'SYNCED'
      message.value = successMessage || '进度已同步'
    } else if (pendingCount.value > 0) {
      status.value = 'PENDING'
      message.value = '进度已保留，播放可继续。'
    } else {
      status.value = 'SYNCED'
      message.value = '进度已同步'
    }
  }

  function enqueueCurrentSample(current: ProgressSyncContext): void {
    const progressQueue = ensureQueue()
    const sample = latestSampleVideoId.value === current.videoId
      ? latestSample.value
      : cleanSample(current.sample)
    const watchedDeltaSec = latestSampleVideoId.value === current.videoId
      ? accumulatedDelta.value
      : sample.watchedDeltaSec
    const eventId = newEventId()
    progressQueue.enqueue({
      courseId: current.courseId,
      videoId: current.videoId,
      queuedAt: new Date().toISOString(),
      payload: {
        sessionId: activeVideoId.value === current.videoId && activeSessionId.value
          ? activeSessionId.value
          : current.sessionId,
        eventId,
        sequence: nextSequences.value[current.videoId] ?? current.nextSequence,
        positionSec: sample.positionSec,
        watchedDeltaSec,
        clientOccurredAt: new Date().toISOString(),
      },
    })
    accumulatedDelta.value = 0
    unsavedSample = false
    pendingCount.value = progressQueue.pendingCount()
  }

  async function performSave(_reason: ProgressSaveReason): Promise<void> {
    const current = context.value
    const sessionId = activeVideoId.value === current.videoId && activeSessionId.value
      ? activeSessionId.value
      : current.sessionId
    if (!current.videoId || !sessionId) return

    status.value = 'SAVING'
    message.value = '正在同步进度'
    try {
      const progressQueue = ensureQueue()
      do {
        if (!progressQueue.pendingFor(current.courseId, current.videoId)) {
          if (!unsavedSample) break
          enqueueCurrentSample(current)
        }
        pendingCount.value = progressQueue.pendingCount()
        await flushResults()
      } while (
        context.value.courseId === current.courseId
        && context.value.videoId === current.videoId
        && unsavedSample
        && !progressQueue.pendingFor(current.courseId, current.videoId)
      )
    } catch (error) {
      status.value = 'PENDING'
      message.value = error instanceof Error
        ? `进度已保留：${error.message}`
        : '进度已保留，播放可继续。'
    } finally {
      context.value.onMessage?.(message.value)
    }
  }

  function save(reason: ProgressSaveReason): Promise<void> {
    const generation = userGeneration
    const task = saveChain.then(async () => {
      if (generation !== userGeneration) return
      const ready = videoReady.get(context.value.videoId)
      if (ready) await ready
      if (generation !== userGeneration) return
      await performSave(reason)
    })
    saveChain = task.then(() => undefined, () => undefined)
    return task
  }

  async function performRetry(): Promise<void> {
    status.value = 'SAVING'
    try {
      await flushResults()
    } catch (error) {
      status.value = 'PENDING'
      message.value = error instanceof Error
        ? `进度同步失败：${error.message}`
        : '进度同步失败，事件已保留。'
    } finally {
      context.value.onMessage?.(message.value)
    }
  }

  function retry(): Promise<void> {
    const generation = userGeneration
    const task = saveChain.then(async () => {
      if (generation !== userGeneration) return
      const ready = videoReady.get(context.value.videoId)
      if (ready) await ready
      if (generation !== userGeneration) return
      await performRetry()
    })
    saveChain = task.then(() => undefined, () => undefined)
    return task
  }

  async function setVideo(videoId: string): Promise<void> {
    const generation = userGeneration
    const token = ++videoToken
    const courseId = context.value.courseId
    const initialSample = cleanSample(context.value.sample)
    const sampleVersion = sampleVersions.value[videoId] ?? 0
    activeVideoId.value = videoId
    latestSampleVideoId.value = videoId
    latestSample.value = initialSample
    accumulatedDelta.value = initialSample.watchedDeltaSec
    unsavedSample = initialSample.watchedDeltaSec > 0

    let releaseReady = () => {}
    const ready = new Promise<void>((resolve) => {
      releaseReady = resolve
    })
    videoReady.set(videoId, ready)
    let setupSucceeded = false

    try {
      const session = await createOrResumeLearningSession(courseId, videoId)
      if (token !== videoToken || generation !== userGeneration) return
      activeSessionId.value = session.sessionId
      context.value.onSession?.(session)

      let progress: VideoProgressData | null = null
      try {
        progress = await getVideoProgress(courseId, videoId)
      } catch (error) {
        if (token !== videoToken || generation !== userGeneration) return
        if (isSessionLost(error)) throw error
        // The session response already carries the per-video nextSequence.  A
        // failed progress GET must not turn the first real playback event into
        // the server's zero-delta first event.
      }
      if (token !== videoToken || generation !== userGeneration) return
      if (progress) {
        const knownVersion = progressVersions.value[videoId] ?? -1
        if (progress.progressVersion >= knownVersion) {
          progressVersions.value = {
            ...progressVersions.value,
            [videoId]: progress.progressVersion,
          }
          nextSequences.value = {
            ...nextSequences.value,
            [videoId]: Math.max(nextSequences.value[videoId] ?? 0, progress.nextSequence),
          }
          context.value.onProgress(toSnapshot(
            (sampleVersions.value[videoId] ?? 0) === sampleVersion
              ? progress
              : { ...progress, positionSec: latestSample.value.positionSec },
          ))
        }
      }

      // A late GET may refresh sequence/version metadata, but it must never replace
      // a playback sample reported while the request was in flight.
      if ((sampleVersions.value[videoId] ?? 0) === sampleVersion) {
        latestSample.value = initialSample
        accumulatedDelta.value = initialSample.watchedDeltaSec
        unsavedSample = initialSample.watchedDeltaSec > 0
      }

      message.value = '进度已恢复'
      status.value = 'IDLE'
      const progressQueue = ensureQueue()
      if (!progressQueue.pendingFor(courseId, videoId)) {
        // The server deliberately gives the first event zero valid delta.  Seed
        // that baseline on every restore so the first real playback sample can use
        // nextSequence and a short video can complete on its first ended event.
        progressQueue.enqueue({
          courseId,
          videoId,
          queuedAt: new Date().toISOString(),
          payload: {
            sessionId: session.sessionId,
            eventId: newEventId(),
            sequence: nextSequences.value[videoId] ?? progress?.nextSequence ?? session.nextSequence,
            positionSec: initialSample.positionSec,
            watchedDeltaSec: 0,
            clientOccurredAt: new Date().toISOString(),
          },
        })
        pendingCount.value = progressQueue.pendingCount()
      }
      await flushResults()
      setupSucceeded = true
    } catch (error) {
      if (token !== videoToken || generation !== userGeneration) return
      status.value = 'FAILED'
      message.value = error instanceof Error ? `进度恢复失败：${error.message}` : '进度恢复失败'
    } finally {
      if (videoReady.get(videoId) === ready) videoReady.delete(videoId)
      releaseReady()
    }

    if (!setupSucceeded || token !== videoToken || generation !== userGeneration) return
    const current = context.value
    if (
      current.videoId === videoId
      && unsavedSample
      && !ensureQueue().pendingFor(courseId, videoId)
    ) {
      await save('periodic')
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
