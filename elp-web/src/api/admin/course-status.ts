import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'
import type { CoursePreviewData } from '@/api/management/preview'

export interface CourseStatusPayload {
  action: 'OFFLINE' | 'REPUBLISH'
  reason: string
  version: number
}

export async function changeCourseStatus(
  courseId: string,
  payload: CourseStatusPayload,
  idempotencyKey: string,
): Promise<CoursePreviewData> {
  const response = await apiClient.patch<ApiEnvelope<CoursePreviewData>>(
    `/admin/courses/${courseId}/status`,
    payload,
    { headers: { 'Idempotency-Key': idempotencyKey } },
  )
  const data = response.data?.data
  if (!data || typeof data.id !== 'string') {
    throw new ApiError('课程状态响应格式不正确', 'INVALID_RESPONSE')
  }
  return data
}
