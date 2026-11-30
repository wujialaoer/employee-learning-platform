import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'
import type { CommentReply } from '@/api/comment-types'

import type {
  ManagementCommentItem,
  ManagementCommentListData,
  ManagementCommentQuery,
} from './comment-types'

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

export async function getManagementComments(
  query: ManagementCommentQuery = {},
): Promise<ManagementCommentListData> {
  const params = new URLSearchParams()
  if (query.courseId) params.set('courseId', query.courseId)
  if (query.replied !== undefined) params.set('replied', String(query.replied))
  if (query.createdFrom) params.set('createdFrom', query.createdFrom)
  if (query.createdTo) params.set('createdTo', query.createdTo)
  if (query.page) params.set('page', String(query.page))
  if (query.pageSize) params.set('pageSize', String(query.pageSize))
  const response = await apiClient.get<ApiEnvelope<ManagementCommentListData>>(
    '/management/comments',
    { params },
  )
  return unwrapData(response.data)
}

export async function createCommentReply(
  commentId: string,
  content: string,
): Promise<CommentReply> {
  const response = await apiClient.post<ApiEnvelope<CommentReply>>(
    `/management/comments/${commentId}/replies`,
    { content },
  )
  return unwrapData(response.data)
}
