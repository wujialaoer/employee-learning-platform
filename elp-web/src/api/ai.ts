import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

export interface AiQuestionRequest {
  question: string
}

export interface AiCitation {
  chapterId: string
  videoId: string
  title: string
  startSec: number
}

export interface AiQuestionData {
  questionId: string
  answer: string
  citations: AiCitation[]
  degraded: boolean
  disclaimer: string
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function invalidResponse(): never {
  throw new ApiError('AI 问答响应格式不正确', 'INVALID_RESPONSE')
}

function parseResponse(data: unknown): AiQuestionData {
  if (
    !isRecord(data)
    || typeof data.questionId !== 'string'
    || !data.questionId
    || typeof data.answer !== 'string'
    || typeof data.degraded !== 'boolean'
    || typeof data.disclaimer !== 'string'
    || !Array.isArray(data.citations)
  ) {
    return invalidResponse()
  }

  const citations: AiCitation[] = []
  for (const item of data.citations) {
    if (
      !isRecord(item)
      || typeof item.chapterId !== 'string'
      || typeof item.videoId !== 'string'
      || typeof item.title !== 'string'
      || typeof item.startSec !== 'number'
      || !Number.isInteger(item.startSec)
      || item.startSec < 0
    ) {
      return invalidResponse()
    }
    citations.push({
      chapterId: item.chapterId,
      videoId: item.videoId,
      title: item.title,
      startSec: item.startSec,
    })
  }

  return {
    questionId: data.questionId,
    answer: data.answer,
    citations,
    degraded: data.degraded,
    disclaimer: data.disclaimer,
  }
}

export async function askAiQuestion(courseId: string, payload: AiQuestionRequest): Promise<AiQuestionData> {
  const response = await apiClient.post<ApiEnvelope<AiQuestionData>>(
    `/courses/${encodeURIComponent(courseId)}/ai/questions`,
    payload,
    { timeout: 200_000 },
  )
  return parseResponse(response.data?.data)
}
