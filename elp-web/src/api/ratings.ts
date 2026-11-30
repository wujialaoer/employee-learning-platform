import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

import type { RatingData } from './rating-types'

function unwrapData(envelope: ApiEnvelope<RatingData> | undefined): RatingData {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

export async function getCourseRating(courseId: string): Promise<RatingData> {
  const response = await apiClient.get<ApiEnvelope<RatingData>>(`/courses/${courseId}/rating`)
  return unwrapData(response.data)
}

export async function saveCourseRating(courseId: string, rating: number): Promise<RatingData> {
  const response = await apiClient.put<ApiEnvelope<RatingData>>(
    `/courses/${courseId}/rating`,
    { rating },
  )
  return unwrapData(response.data)
}
