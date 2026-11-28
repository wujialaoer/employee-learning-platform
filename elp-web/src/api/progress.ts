import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'
import type { SaveVideoProgressPayload, VideoProgressData, VideoProgressSaveData } from './progress-types'

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

export async function getVideoProgress(courseId: string, videoId: string): Promise<VideoProgressData> {
  const response = await apiClient.get<ApiEnvelope<VideoProgressData>>(`/courses/${courseId}/videos/${videoId}/progress`)
  const data = unwrapData(response.data)
  if (!data || typeof data.nextSequence !== 'number' || typeof data.videoId !== 'string') {
    throw new ApiError('进度响应格式不正确', 'INVALID_RESPONSE')
  }
  return data
}

export async function saveVideoProgress(
  courseId: string,
  videoId: string,
  payload: SaveVideoProgressPayload,
): Promise<VideoProgressSaveData> {
  const response = await apiClient.put<ApiEnvelope<VideoProgressSaveData>>(
    `/courses/${courseId}/videos/${videoId}/progress`,
    payload,
  )
  const data = unwrapData(response.data)
  if (!data || !['APPLIED', 'STALE'].includes(data.processingResult)) {
    throw new ApiError('进度处理结果格式不正确', 'INVALID_RESPONSE')
  }
  return data
}
