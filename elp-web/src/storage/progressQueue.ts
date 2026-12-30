import type { SaveVideoProgressPayload } from '@/api/progress-types'

export interface QueuedProgressEvent {
  courseId: string
  videoId: string
  payload: SaveVideoProgressPayload
  queuedAt: string
  sequenceBaseEventId?: string
  deferred?: { positionSec: number; watchedDeltaSec: number }
}

const PREFIX = 'elp:progress:pending:'

function storageKey(userId: string): string {
  return `${PREFIX}${encodeURIComponent(userId)}`
}

function isQueuedEvent(value: unknown): value is QueuedProgressEvent {
  if (!value || typeof value !== 'object') return false
  const event = value as Partial<QueuedProgressEvent>
  const payload = event.payload
  return typeof event.courseId === 'string'
    && typeof event.videoId === 'string'
    && typeof event.queuedAt === 'string'
    && !!payload
    && typeof payload.eventId === 'string'
    && typeof payload.sessionId === 'string'
    && Number.isInteger(payload.sequence)
    && payload.sequence > 0
    && Number.isFinite(payload.positionSec)
    && Number.isFinite(payload.watchedDeltaSec)
    && typeof payload.clientOccurredAt === 'string'
    && (
      event.sequenceBaseEventId === undefined
      || typeof event.sequenceBaseEventId === 'string'
    )
    && (
      event.deferred === undefined
      || (
        Number.isFinite(event.deferred.positionSec)
        && Number.isFinite(event.deferred.watchedDeltaSec)
      )
    )
}

export function loadProgressQueue(userId: string): QueuedProgressEvent[] {
  try {
    const raw = sessionStorage.getItem(storageKey(userId))
    if (!raw) return []
    const parsed: unknown = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed.filter(isQueuedEvent) : []
  } catch {
    return []
  }
}

export function storeProgressQueue(userId: string, events: QueuedProgressEvent[]): void {
  try {
    if (events.length === 0) sessionStorage.removeItem(storageKey(userId))
    else sessionStorage.setItem(storageKey(userId), JSON.stringify(events))
  } catch {
    // 存储不可用时由同步层保留内存队列，不阻断播放。
  }
}

export function clearProgressQueue(userId: string): void {
  try {
    sessionStorage.removeItem(storageKey(userId))
  } catch {
    // 无可用浏览器存储时无需清理。
  }
}
