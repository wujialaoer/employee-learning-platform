import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

import type {
  AdminCommentListData,
  AdminCommentQuery,
  ModerationPayload,
  ModerationResult,
} from './comment-types'

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

export async function getAdminComments(
  query: AdminCommentQuery = {},
): Promise<AdminCommentListData> {
  const params = new URLSearchParams()
  if (query.keyword) params.set('keyword', query.keyword)
  if (query.courseId) params.set('courseId', query.courseId)
  if (query.moderationStatus) params.set('moderationStatus', query.moderationStatus)
  if (query.createdFrom) params.set('createdFrom', query.createdFrom)
  if (query.createdTo) params.set('createdTo', query.createdTo)
  if (query.page) params.set('page', String(query.page))
  if (query.pageSize) params.set('pageSize', String(query.pageSize))
  const response = await apiClient.get<ApiEnvelope<AdminCommentListData>>(
    '/admin/comments',
    { params },
  )
  return unwrapData(response.data)
}

export async function moderateComment(
  commentId: string,
  payload: ModerationPayload,
  idempotencyKey: string,
): Promise<ModerationResult> {
  const response = await apiClient.post<ApiEnvelope<ModerationResult>>(
    `/admin/comments/${commentId}/moderation`,
    payload,
    { headers: { 'Idempotency-Key': idempotencyKey } },
  )
  return unwrapData(response.data)
}
