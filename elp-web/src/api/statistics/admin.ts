import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'
import type { CourseStatisticsItem, StatisticsRange } from './types'

export interface CourseStatisticsQuery {
  keyword?: string
  courseId?: string
  categoryId?: string
  lecturerId?: string
  range?: StatisticsRange
  dateFrom?: string
  dateTo?: string
  sort?: 'learnerCount' | 'completedLearnerCount' | 'completedVideoCount' | 'averageRating'
  page?: number
  pageSize?: number
}

export interface CourseStatisticsListData {
  items: CourseStatisticsItem[]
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
