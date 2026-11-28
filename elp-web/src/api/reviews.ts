import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

import type { CreateReviewPayload, ReviewItem, ReviewListData } from './review-types'

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

export async function getCourseReviews(
  courseId: string,
  params: { rating?: number; page?: number; pageSize?: number } = {},
): Promise<ReviewListData> {
  const query = new URLSearchParams()
  if (params.rating) query.set('rating', String(params.rating))
  if (params.page) query.set('page', String(params.page))
  if (params.pageSize) query.set('pageSize', String(params.pageSize))
  const response = await apiClient.get<ApiEnvelope<ReviewListData>>(
    `/courses/${courseId}/reviews`,
    { params: query },
  )
  return unwrapData(response.data)
}

export async function createCourseReview(
  courseId: string,
  payload: CreateReviewPayload,
): Promise<ReviewItem> {
  const response = await apiClient.post<ApiEnvelope<ReviewItem>>(
    `/courses/${courseId}/reviews`,
    payload,
  )
  return unwrapData(response.data)
}
