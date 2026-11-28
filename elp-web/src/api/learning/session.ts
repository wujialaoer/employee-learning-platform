import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

export interface CurrentLearningVideo {
  id: string
  chapterId: string
  title: string
  durationSec: number
}

export interface LearningSessionData {
  sessionId: string
  sessionKey: string
  nextSequence: number
  expiresAt: string
  currentVideo: CurrentLearningVideo
  learning: {
    status: 'NOT_STARTED' | 'IN_PROGRESS' | 'COMPLETED'
    completedVideoCount: number
    totalVideoCount: number
  }
  playback: {
    completed: boolean
    startMode: 'RESUME' | 'FROM_START'
    recommendedStartSec: number
    resumePositionSec: number
  }
}

const SESSION_KEY_STORAGE = 'elp:learning:sessionKey'

export function loadLearningSessionKey(): string {
  try {
    return sessionStorage.getItem(SESSION_KEY_STORAGE) ?? ''
  } catch {
    return ''
  }
}

export function createLearningSessionKey(): string {
  const existing = loadLearningSessionKey()
  if (existing) return existing
  const key = typeof globalThis.crypto?.randomUUID === 'function'
    ? globalThis.crypto.randomUUID()
    : `learning-${Date.now()}-${Math.random().toString(16).slice(2)}`
  try {
    sessionStorage.setItem(SESSION_KEY_STORAGE, key)
  } catch {
    // 存储不可用时仍可使用内存键完成当前学习，退出清理由现有流程负责。
  }
  return key
}

export async function createOrResumeLearningSession(
  courseId: string,
  videoId: string,
  sessionKey = loadLearningSessionKey() || createLearningSessionKey(),
): Promise<LearningSessionData> {
  const response = await apiClient.post<ApiEnvelope<LearningSessionData>>(
    `/courses/${courseId}/learning-sessions`,
    { sessionKey, videoId },
  )
  const data = response.data?.data
  if (!data?.sessionId || !data.currentVideo || !data.playback) {
    throw new ApiError('学习会话响应格式不正确', 'INVALID_RESPONSE')
  }
  return data
}
