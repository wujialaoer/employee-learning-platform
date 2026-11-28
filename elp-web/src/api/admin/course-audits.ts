import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'
import type { CourseListData, CourseStatus } from '@/api/management/types'

export type CourseAuditStatus = Exclude<CourseStatus, 'DRAFT'>

export interface CourseAuditQuery {
  keyword?: string
  lecturerId?: string
  categoryId?: string
  status?: CourseAuditStatus
  submittedFrom?: string
  submittedTo?: string
  page?: number
  pageSize?: number
}

function unwrapData(envelope: ApiEnvelope<CourseListData> | undefined): CourseListData {
  const data = envelope?.data
  if (!data || !Array.isArray(data.items)) {
    throw new ApiError('审核列表响应格式不正确', 'INVALID_RESPONSE')
  }
  return data
}

export async function getCourseAudits(query: CourseAuditQuery = {}): Promise<CourseListData> {
  const params = new URLSearchParams()
  if (query.keyword?.trim()) params.set('keyword', query.keyword.trim())
  if (query.lecturerId?.trim()) params.set('lecturerId', query.lecturerId.trim())
  if (query.categoryId) params.set('categoryId', query.categoryId)
  if (query.status) params.set('status', query.status)
  if (query.submittedFrom) params.set('submittedFrom', query.submittedFrom)
  if (query.submittedTo) params.set('submittedTo', query.submittedTo)
  if (query.page) params.set('page', String(query.page))
  if (query.pageSize) params.set('pageSize', String(query.pageSize))
  const response = await apiClient.get<ApiEnvelope<CourseListData>>('/admin/course-audits', { params })
  return unwrapData(response.data)
}
