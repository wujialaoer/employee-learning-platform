export interface VideoProgressData {
  videoId: string
  status: 'NOT_STARTED' | 'IN_PROGRESS' | 'COMPLETED'
  positionSec: number
  durationSec: number
  validWatchedSec: number
  completed: boolean
  lastSequence: number
  nextSequence: number
  progressVersion: number
  updatedAt: string | null
}

export interface VideoProgressSaveData extends VideoProgressData {
  processingResult: 'APPLIED' | 'STALE'
}

export interface SaveVideoProgressPayload {
  sessionId: string
  eventId: string
  sequence: number
  positionSec: number
  watchedDeltaSec: number
  clientOccurredAt: string
}
