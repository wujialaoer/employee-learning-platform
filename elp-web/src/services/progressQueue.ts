import { ApiError } from '@/api/client'
import { getVideoProgress, saveVideoProgress } from '@/api/progress'
import type { VideoProgressSaveData } from '@/api/progress-types'
import { createOrResumeLearningSession } from '@/api/learning/session'
import type { LearningSessionData } from '@/api/learning/session'
import { loadProgressQueue, storeProgressQueue } from '@/storage/progressQueue'
import type { QueuedProgressEvent } from '@/storage/progressQueue'

export interface QueueHooks {
  queryProgress?: typeof getVideoProgress
  resumeSession?: (
    courseId: string,
    videoId: string,
  ) => Promise<LearningSessionData>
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
const POSITION_EPSILON = 0.001

function videoKey(courseId: string, videoId: string): string {
  return `${courseId}:${videoId}`
}

type SequencedProgressEvent = QueuedProgressEvent & {
  sequenceBaseEventId?: string
}

function sequenceBaseEventId(event: QueuedProgressEvent): string | undefined {
  return (event as SequencedProgressEvent).sequenceBaseEventId
}

function cleanSample(sample: { positionSec: number; watchedDeltaSec: number }) {
  return {
    positionSec: Number.isFinite(sample.positionSec) ? Math.max(sample.positionSec, 0) : 0,
    watchedDeltaSec: Number.isFinite(sample.watchedDeltaSec)
      ? Math.max(sample.watchedDeltaSec, 0)
      : 0,
  }
}

export class ProgressEventQueue {
  private events: SequencedProgressEvent[]
  private flushPromise: Promise<Map<string, QueueItemResult>> | null = null

  constructor(
    private readonly userId: string,
    private readonly sender: SendProgress = defaultSender,
  ) {
    this.events = loadProgressQueue(userId) as SequencedProgressEvent[]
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

  private lastPendingFor(courseId: string, videoId: string): QueuedProgressEvent | undefined {
    return [...this.events]
      .filter((event) => event.courseId === courseId && event.videoId === videoId)
      .sort((left, right) =>
        left.payload.sequence - right.payload.sequence
        || left.queuedAt.localeCompare(right.queuedAt),
      )
      .at(-1)
  }

  defer(
    courseId: string,
    videoId: string,
    sample: { positionSec: number; watchedDeltaSec: number },
  ): void {
    const event = this.lastPendingFor(courseId, videoId)
    if (!event) return
    const nextSample = cleanSample(sample)
    const previousPosition = event.deferred?.positionSec ?? event.payload.positionSec

    if (nextSample.positionSec + POSITION_EPSILON < previousPosition) {
      // Preserve the old cycle before recording the rewind baseline.  Predicted
      // sequences keep storage order stable; an explicit base-event marker lets
      // flush rebase only these dependent events, never genuine duplicate/STALE
      // events that happen to share a sequence.
      let sequence = event.payload.sequence + 1
      let baseEventId = event.payload.eventId
      if (event.deferred) {
        const deferred = event.deferred
        const continuationEventId = newQueueEventId()
        event.deferred = undefined
        this.enqueue({
          courseId,
          videoId,
          queuedAt: new Date().toISOString(),
          sequenceBaseEventId: baseEventId,
          payload: {
            ...event.payload,
            eventId: continuationEventId,
            sequence,
            positionSec: deferred.positionSec,
            watchedDeltaSec: deferred.watchedDeltaSec,
            clientOccurredAt: new Date().toISOString(),
          },
        })
        baseEventId = continuationEventId
        sequence += 1
      }
      const rewind: SequencedProgressEvent = {
        courseId,
        videoId,
        queuedAt: new Date().toISOString(),
        sequenceBaseEventId: baseEventId,
        payload: {
          ...event.payload,
          eventId: newQueueEventId(),
          sequence,
          positionSec: nextSample.positionSec,
          watchedDeltaSec: 0,
          clientOccurredAt: new Date().toISOString(),
        },
      }
      if (nextSample.watchedDeltaSec > 0) {
        rewind.deferred = {
          positionSec: nextSample.positionSec,
          watchedDeltaSec: nextSample.watchedDeltaSec,
        }
      }
      this.enqueue(rewind)
      this.persist()
      return
    }

    event.deferred = {
      positionSec: nextSample.positionSec,
      watchedDeltaSec: (event.deferred?.watchedDeltaSec ?? 0) + nextSample.watchedDeltaSec,
    }
    this.persist()
  }

  remove(eventId: string): void {
    this.events = this.events.filter((event) => event.payload.eventId !== eventId)
    this.persist()
  }

  flush(hooks: QueueHooks = {}): Promise<Map<string, QueueItemResult>> {
    const previous = this.flushPromise
    const run = (previous ?? Promise.resolve())
      .catch(() => undefined)
      .then(() => this.flushAll(hooks))
    const tracked = run.finally(() => {
      if (this.flushPromise === tracked) this.flushPromise = null
    })
    this.flushPromise = tracked
    return tracked
  }

  private async flushAll(hooks: QueueHooks): Promise<Map<string, QueueItemResult>> {
    const results = new Map<string, QueueItemResult>()
    const retryCounts = new Map<string, number>()
    const nextSequences = new Map<string, number>()
    const blockedVideos = new Set<string>()
    const query = hooks.queryProgress ?? getVideoProgress
    const resume = hooks.resumeSession ?? createOrResumeLearningSession
    const refreshCsrf = hooks.refreshCsrf ?? (async () => true)

    while (this.events.length > 0) {
      const event = [...this.events]
        .filter((item) => !blockedVideos.has(videoKey(item.courseId, item.videoId)))
        .sort((left, right) =>
          left.courseId.localeCompare(right.courseId)
          || left.videoId.localeCompare(right.videoId)
          || left.payload.sequence - right.payload.sequence
          || left.queuedAt.localeCompare(right.queuedAt),
        )[0]
      if (!event) break

      const key = videoKey(event.courseId, event.videoId)
      const baseEventId = sequenceBaseEventId(event)
      const knownNext = baseEventId ? nextSequences.get(baseEventId) : undefined
      if (knownNext !== undefined && event.payload.sequence !== knownNext) {
        event.payload.sequence = knownNext
        this.persist()
      }
      const retried = (retryCounts.get(event.payload.eventId) ?? 0) > 0
      const fail = (error: unknown) => {
        results.set(event.payload.eventId, { ok: false, videoId: event.videoId, error })
        // Keep later events for this video queued, but never let one blocked video
        // prevent independent videos from syncing.
        blockedVideos.add(key)
      }

      try {
        const data = await this.sender(event.courseId, event.videoId, { ...event.payload })
        const deferred = event.deferred
        this.remove(event.payload.eventId)
        retryCounts.delete(event.payload.eventId)
        nextSequences.set(event.payload.eventId, data.nextSequence)
        results.set(event.payload.eventId, { ok: true, videoId: event.videoId, data })
        if (
          deferred
          && (
            deferred.watchedDeltaSec > 0
            || Math.abs(deferred.positionSec - data.positionSec) > POSITION_EPSILON
          )
        ) {
          const queuedAt = new Date().toISOString()
          const clientOccurredAt = new Date().toISOString()
          if (deferred.positionSec + POSITION_EPSILON < data.positionSec) {
            // Backwards-compatible recovery for a deferred rewind persisted by an
            // older client: first establish the new cycle, then send its delta.
            const rewind: SequencedProgressEvent = {
              courseId: event.courseId,
              videoId: event.videoId,
              queuedAt,
              sequenceBaseEventId: event.payload.eventId,
              payload: {
                ...event.payload,
                eventId: newQueueEventId(),
                sequence: data.nextSequence,
                positionSec: deferred.positionSec,
                watchedDeltaSec: 0,
                clientOccurredAt,
              },
            }
            if (deferred.watchedDeltaSec > 0) {
              rewind.deferred = {
                positionSec: deferred.positionSec,
                watchedDeltaSec: deferred.watchedDeltaSec,
              }
            }
            this.enqueue(rewind)
          } else {
            this.enqueue({
              courseId: event.courseId,
              videoId: event.videoId,
              queuedAt,
              sequenceBaseEventId: event.payload.eventId,
              payload: {
                ...event.payload,
                eventId: newQueueEventId(),
                sequence: data.nextSequence,
                positionSec: deferred.positionSec,
                watchedDeltaSec: deferred.watchedDeltaSec,
                clientOccurredAt,
              },
            })
          }
        }
      } catch (error) {
        if (error instanceof ApiError && error.code === 'SEQUENCE_CONFLICT' && !retried) {
          try {
            const progress = await query(event.courseId, event.videoId)
            event.payload.sequence = progress.nextSequence
            nextSequences.set(event.payload.eventId, progress.nextSequence)
            this.persist()
            retryCounts.set(event.payload.eventId, 1)
            continue
          } catch (queryError) {
            fail(queryError)
            continue
          }
        }
        if (error instanceof ApiError && error.code === 'SESSION_SUPERSEDED' && !retried) {
          try {
            const session = await resume(event.courseId, event.videoId)
            event.payload.sessionId = session.sessionId
            event.payload.sequence = session.nextSequence
            nextSequences.set(event.payload.eventId, session.nextSequence)
            this.persist()
            retryCounts.set(event.payload.eventId, 1)
            continue
          } catch (sessionError) {
            fail(sessionError)
            continue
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
        fail(error)
      }
    }
    return results
  }

  private persist(): void {
    storeProgressQueue(this.userId, this.events)
  }
}
