import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

import type {
  CategorySummary,
  CourseDetailData,
  CourseListData,
  CourseListQuery,
} from './types'

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

export async function getCourseCategories(): Promise<CategorySummary[]> {
  const response = await apiClient.get<ApiEnvelope<CategorySummary[]>>('/categories')
  const data = unwrapData(response.data)
  if (!Array.isArray(data)) throw new ApiError('分类响应格式不正确', 'INVALID_RESPONSE')
  return data
}

export async function getCourseCatalog(query: CourseListQuery = {}): Promise<CourseListData> {
  const params = new URLSearchParams()
  if (query.keyword?.trim()) params.set('keyword', query.keyword.trim())
  if (query.categoryId) params.set('categoryId', query.categoryId)
  if (query.sort) params.set('sort', query.sort)
  if (query.page) params.set('page', String(query.page))
  if (query.pageSize) params.set('pageSize', String(query.pageSize))
  const response = await apiClient.get<ApiEnvelope<CourseListData>>('/courses', { params })
  const data = unwrapData(response.data)
  if (!data || !Array.isArray(data.items)) throw new ApiError('课程列表响应格式不正确', 'INVALID_RESPONSE')
  return data
}

export async function getCourseDetail(courseId: string): Promise<CourseDetailData> {
  const response = await apiClient.get<ApiEnvelope<CourseDetailData>>(`/courses/${courseId}`)
  const data = unwrapData(response.data)
  if (!data || !data.course || !Array.isArray(data.chapters)) {
    throw new ApiError('课程详情响应格式不正确', 'INVALID_RESPONSE')
  }
  return data
}
