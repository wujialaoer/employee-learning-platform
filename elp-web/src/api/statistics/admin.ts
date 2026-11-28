import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'
import type { CourseRanking } from './types'

export interface CourseStatisticsQuery {
  keyword?: string
  courseId?: string
  categoryId?: string
  lecturerId?: string
  dateFrom?: string
  dateTo?: string
  sort?: 'learnerCount' | 'completedLearnerCount' | 'completedVideoCount' | 'averageRating'
  page?: number
  pageSize?: number
}

export interface CourseStatisticsListData {
  items: CourseRanking[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

export interface LearnerStatisticsItem {
  learner: { id: string; displayName: string }
  status: 'NOT_STARTED' | 'IN_PROGRESS' | 'COMPLETED'
  completedVideoCount: number
  totalVideoCount: number
  lastLearnedAt: string | null
  startedAt: string | null
  completedAt: string | null
}

export interface LearnerStatisticsListData {
  items: LearnerStatisticsItem[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

export interface LearnerCourseRecord {
  courseId: string
  courseTitle: string
  lecturer: { id: string; displayName: string }
  status: 'NOT_STARTED' | 'IN_PROGRESS' | 'COMPLETED'
  completedVideoCount: number
  totalVideoCount: number
  lastLearnedAt: string | null
  startedAt: string | null
  completedAt: string | null
}

export interface LearnerDetailData {
  learner: { id: string; username: string; displayName: string }
  scope: 'OWN_COURSES' | 'ALL_COURSES'
  items: LearnerCourseRecord[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

export async function getAdminCourseStatistics(query: CourseStatisticsQuery = {}): Promise<CourseStatisticsListData> {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== '') params.set(key, String(value))
  }
  const response = await apiClient.get<ApiEnvelope<CourseStatisticsListData>>(
    '/management/statistics/courses',
    { params },
  )
  const data = unwrapData(response.data)
  if (!Array.isArray(data?.items)) throw new ApiError('课程统计响应格式不正确', 'INVALID_RESPONSE')
  return data
}

export interface LearnerStatisticsQuery {
  dateFrom?: string
  dateTo?: string
  courseId?: string
  categoryId?: string
  status?: 'NOT_STARTED' | 'IN_PROGRESS' | 'COMPLETED'
  page?: number
  pageSize?: number
}

export async function getLearnerStatistics(
  userId: string,
  query: LearnerStatisticsQuery = {},
): Promise<LearnerDetailData> {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== '') params.set(key, String(value))
  }
  const response = await apiClient.get<ApiEnvelope<LearnerDetailData>>(
    `/management/statistics/learners/${userId}`,
    { params },
  )
  const data = unwrapData(response.data)
  if (!data?.learner || !Array.isArray(data.items)) {
    throw new ApiError('学员跨课程明细响应格式不正确', 'INVALID_RESPONSE')
  }
  return data
}

export async function getCourseLearners(
  courseId: string,
  query: { keyword?: string; status?: string; page?: number; pageSize?: number } = {},
): Promise<LearnerStatisticsListData> {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== '') params.set(key, String(value))
  }
  const response = await apiClient.get<ApiEnvelope<LearnerStatisticsListData>>(
    `/management/statistics/courses/${courseId}/learners`,
    { params },
  )
  const data = unwrapData(response.data)
  if (!Array.isArray(data?.items)) throw new ApiError('学员明细响应格式不正确', 'INVALID_RESPONSE')
  return data
}
