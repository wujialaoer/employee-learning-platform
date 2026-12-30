import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'
import type { LecturerRef } from '@/api/management/types'

export interface AdminDashboardSummary {
  pendingReviewCount: number
  courseCount: number
  publishedCourseCount: number
  learnerCount: number
  pendingModerationCount: number
}

export interface AdminLearningStatusDistribution {
  notStartedCount: number
  inProgressCount: number
  completedCount: number
}

export interface AdminAuditRecord {
  id: string
  courseId: string
  courseTitle: string
  lecturer?: LecturerRef
  action: 'SUBMIT' | 'APPROVE' | 'REJECT' | 'OFFLINE' | 'REPUBLISH' | 'EDIT'
  operator: LecturerRef
  fromStatus: 'DRAFT' | 'PENDING_REVIEW' | 'PUBLISHED' | 'REJECTED' | 'OFFLINE' | null
  toStatus: 'DRAFT' | 'PENDING_REVIEW' | 'PUBLISHED' | 'REJECTED' | 'OFFLINE'
  courseVersion?: number
  reason: string | null
  createdAt: string
}

export interface AdminDashboardData {
  summary: AdminDashboardSummary
  learningStatusDistribution: AdminLearningStatusDistribution
  recentAuditRecords: AdminAuditRecord[]
}

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

export async function getAdminDashboard(): Promise<AdminDashboardData> {
  const response = await apiClient.get<ApiEnvelope<AdminDashboardData>>('/admin/dashboard')
  const data = unwrapData(response.data)
  if (!data?.summary || !data.learningStatusDistribution || !Array.isArray(data.recentAuditRecords)) {
    throw new ApiError('工作台响应格式不正确', 'INVALID_RESPONSE')
  }
  return data
}
