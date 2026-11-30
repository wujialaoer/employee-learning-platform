import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

import type {
  CommentItem,
  CommentListData,
  CreateCommentPayload,
} from './comment-types'

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

export async function getCourseComments(
  courseId: string,
  params: { page?: number; pageSize?: number } = {},
): Promise<CommentListData> {
  const query = new URLSearchParams()
  if (params.page) query.set('page', String(params.page))
  if (params.pageSize) query.set('pageSize', String(params.pageSize))
  const response = await apiClient.get<ApiEnvelope<CommentListData>>(
    `/courses/${courseId}/comments`,
    { params: query },
  )
  return unwrapData(response.data)
}

export async function createCourseComment(
  courseId: string,
  payload: CreateCommentPayload,
): Promise<CommentItem> {
  const response = await apiClient.post<ApiEnvelope<CommentItem>>(
    `/courses/${courseId}/comments`,
    payload,
  )
  return unwrapData(response.data)
}
