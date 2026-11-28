import { ApiError } from '@/api/client'
import { getVideoProgress, saveVideoProgress } from '@/api/progress'
import type { VideoProgressSaveData } from '@/api/progress-types'
import { createOrResumeLearningSession } from '@/api/learning/session'
import { loadProgressQueue, storeProgressQueue } from '@/storage/progressQueue'
import type { QueuedProgressEvent } from '@/storage/progressQueue'

export interface QueueHooks {
  queryProgress?: typeof getVideoProgress
  resumeSession?: typeof createOrResumeLearningSession
  refreshCsrf?: () => Promise<boolean>
}

export interface QueueItemResult {
  ok: boolean
  videoId: string
  data?: VideoProgressSaveData
  error?: unknown
}

type SendProgress = (
  courseId: string,
  videoId: string,
  payload: QueuedProgressEvent['payload'],
) => Promise<VideoProgressSaveData>

function newQueueEventId(): string {
  if (typeof globalThis.crypto?.randomUUID === 'function') return globalThis.crypto.randomUUID()
  return `progress-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

const defaultSender: SendProgress = saveVideoProgress

export class ProgressEventQueue {
  private events: QueuedProgressEvent[]
  private flushPromise: Promise<Map<string, QueueItemResult>> | null = null

  constructor(
    private readonly userId: string,
    private readonly sender: SendProgress = defaultSender,
  ) {
    this.events = loadProgressQueue(userId)
  }

  pendingCount(): number {
    return this.events.length
  }

  pendingFor(courseId: string, videoId: string): QueuedProgressEvent | undefined {
    return this.events.find((event) => event.courseId === courseId && event.videoId === videoId)
  }

  enqueue(event: QueuedProgressEvent): void {
    const index = this.events.findIndex((item) => item.payload.eventId === event.payload.eventId)
    if (index >= 0) this.events[index] = event
    else this.events.push(event)
    this.persist()
  }

  defer(
    courseId: string,
    videoId: string,
    sample: { positionSec: number; watchedDeltaSec: number },
  ): void {
    const event = this.pendingFor(courseId, videoId)
    if (!event) return
    event.deferred = {
      positionSec: Math.max(sample.positionSec, 0),
      watchedDeltaSec: (event.deferred?.watchedDeltaSec ?? 0) + Math.max(sample.watchedDeltaSec, 0),
    }
    this.persist()
  }

  remove(eventId: string): void {
    this.events = this.events.filter((event) => event.payload.eventId !== eventId)
    this.persist()
  }

  flush(hooks: QueueHooks = {}): Promise<Map<string, QueueItemResult>> {
    if (this.flushPromise) return this.flushPromise
    this.flushPromise = this.flushAll(hooks).finally(() => {
      this.flushPromise = null
    })
    return this.flushPromise
  }

  private async flushAll(hooks: QueueHooks): Promise<Map<string, QueueItemResult>> {
    const results = new Map<string, QueueItemResult>()
    const retryCounts = new Map<string, number>()
    const query = hooks.queryProgress ?? getVideoProgress
    const resume = hooks.resumeSession ?? createOrResumeLearningSession
    const refreshCsrf = hooks.refreshCsrf ?? (async () => true)
    while (this.events.length > 0) {
      const event = [...this.events].sort((left, right) =>
        left.courseId.localeCompare(right.courseId)
        || left.videoId.localeCompare(right.videoId)
        || left.payload.sequence - right.payload.sequence
        || left.queuedAt.localeCompare(right.queuedAt),
      )[0]
      if (!event) break
      const retried = (retryCounts.get(event.payload.eventId) ?? 0) > 0
      try {
        const data = await this.sender(event.courseId, event.videoId, { ...event.payload })
        const deferred = event.deferred
        this.remove(event.payload.eventId)
        retryCounts.delete(event.payload.eventId)
        results.set(event.payload.eventId, { ok: true, videoId: event.videoId, data })
        if (
          deferred
          && (
            deferred.watchedDeltaSec > 0
            || Math.abs(deferred.positionSec - data.positionSec) > 0.001
          )
        ) {
          this.enqueue({
            courseId: event.courseId,
            videoId: event.videoId,
            queuedAt: new Date().toISOString(),
            payload: {
              ...event.payload,
              eventId: newQueueEventId(),
              sequence: data.nextSequence,
              positionSec: deferred.positionSec,
              watchedDeltaSec: deferred.watchedDeltaSec,
              clientOccurredAt: new Date().toISOString(),
            },
          })
        }
      } catch (error) {
        if (error instanceof ApiError && error.code === 'SEQUENCE_CONFLICT' && !retried) {
          try {
            const progress = await query(event.courseId, event.videoId)
            event.payload.sequence = progress.nextSequence
            this.persist()
            retryCounts.set(event.payload.eventId, 1)
            continue
          } catch (queryError) {
            results.set(event.payload.eventId, { ok: false, videoId: event.videoId, error: queryError })
            break
          }
        }
        if (error instanceof ApiError && error.code === 'SESSION_SUPERSEDED' && !retried) {
          try {
            const session = await resume(event.courseId, event.videoId)
            event.payload.sessionId = session.sessionId
            event.payload.sequence = session.nextSequence
            this.persist()
            retryCounts.set(event.payload.eventId, 1)
            continue
          } catch (sessionError) {
            results.set(event.payload.eventId, { ok: false, videoId: event.videoId, error: sessionError })
            break
          }
        }
        if (
          error instanceof ApiError
          && ['CSRF_TOKEN_MISSING', 'CSRF_TOKEN_INVALID'].includes(error.code)
          && !retried
        ) {
          try {
            const refreshed = await refreshCsrf()
            if (refreshed) {
              retryCounts.set(event.payload.eventId, 1)
              continue
            }
          } catch {
            // 刷新失败时保留事件，由用户在网络恢复后重试。
          }
        }
        results.set(event.payload.eventId, { ok: false, videoId: event.videoId, error })
        break
      }
    }
    return results
  }

  private persist(): void {
    storeProgressQueue(this.userId, this.events)
  }
}
