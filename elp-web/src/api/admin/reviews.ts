import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

import type {
  AdminReviewListData,
  AdminReviewQuery,
  ModerationPayload,
  ModerationResult,
} from './review-types'

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

export async function getAdminReviews(
  query: AdminReviewQuery = {},
): Promise<AdminReviewListData> {
  const params = new URLSearchParams()
  if (query.keyword) params.set('keyword', query.keyword)
  if (query.courseId) params.set('courseId', query.courseId)
  if (query.rating) params.set('rating', String(query.rating))
  if (query.moderationStatus) params.set('moderationStatus', query.moderationStatus)
  if (query.createdFrom) params.set('createdFrom', query.createdFrom)
  if (query.createdTo) params.set('createdTo', query.createdTo)
  if (query.page) params.set('page', String(query.page))
  if (query.pageSize) params.set('pageSize', String(query.pageSize))
  const response = await apiClient.get<ApiEnvelope<AdminReviewListData>>(
    '/admin/reviews',
    { params },
  )
  return unwrapData(response.data)
}

export async function moderateReview(
  reviewId: string,
  payload: ModerationPayload,
  idempotencyKey: string,
): Promise<ModerationResult> {
  const response = await apiClient.post<ApiEnvelope<ModerationResult>>(
    `/admin/reviews/${reviewId}/moderation`,
    payload,
    { headers: { 'Idempotency-Key': idempotencyKey } },
  )
  return unwrapData(response.data)
}
