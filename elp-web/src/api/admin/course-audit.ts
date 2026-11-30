import { ApiError, apiClient } from '@/api/client'
import type { CourseDetailData } from '@/api/management/types'
import type { CoursePreviewData } from '@/api/management/preview'
import type { ApiEnvelope } from '@/api/types'

export interface CourseAuditDecision {
  action: 'APPROVE' | 'REJECT'
  reason: string
  version: number
}

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

export async function getCourseAudit(courseId: string): Promise<CoursePreviewData> {
  const response = await apiClient.get<ApiEnvelope<CoursePreviewData>>(`/admin/courses/${courseId}/audit`)
  const data = unwrapData(response.data)
  if (!data || typeof data.id !== 'string' || !Array.isArray(data.auditRecords)) {
    throw new ApiError('审核详情响应格式不正确', 'INVALID_RESPONSE')
  }
  return data
}

export async function decideCourseAudit(
  courseId: string,
  payload: CourseAuditDecision,
  idempotencyKey: string,
): Promise<CourseDetailData> {
  const response = await apiClient.post<ApiEnvelope<CourseDetailData>>(
    `/admin/courses/${courseId}/audit/decision`,
    payload,
    { headers: { 'Idempotency-Key': idempotencyKey } },
  )
  return unwrapData(response.data)
}

export async function submitOfflineCourse(
  courseId: string,
  version: number,
  idempotencyKey: string,
): Promise<CourseDetailData> {
  const response = await apiClient.post<ApiEnvelope<CourseDetailData>>(
    `/management/courses/${courseId}/submit`,
    { version },
    { headers: { 'Idempotency-Key': idempotencyKey } },
  )
  return unwrapData(response.data)
}
