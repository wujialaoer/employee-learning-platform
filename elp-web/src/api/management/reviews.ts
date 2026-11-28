import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

import type {
  ManagementReviewItem,
  ManagementReviewListData,
  ManagementReviewQuery,
  ManagementReviewReply,
} from './review-types'

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

export async function getManagementReviews(
  query: ManagementReviewQuery = {},
): Promise<ManagementReviewListData> {
  const params = new URLSearchParams()
  if (query.courseId) params.set('courseId', query.courseId)
  if (query.rating) params.set('rating', String(query.rating))
  if (query.replied !== undefined) params.set('replied', String(query.replied))
  if (query.createdFrom) params.set('createdFrom', query.createdFrom)
  if (query.createdTo) params.set('createdTo', query.createdTo)
  if (query.page) params.set('page', String(query.page))
  if (query.pageSize) params.set('pageSize', String(query.pageSize))
  const response = await apiClient.get<ApiEnvelope<ManagementReviewListData>>(
    '/management/reviews',
    { params },
  )
  return unwrapData(response.data)
}

export async function putReviewReply(
  reviewId: string,
  payload: { content: string; version: number },
): Promise<ManagementReviewReply> {
  const response = await apiClient.put<ApiEnvelope<ManagementReviewReply>>(
    `/management/reviews/${reviewId}/reply`,
    payload,
  )
  return unwrapData(response.data)
}
