import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

import type {
  LearningDashboardData,
  MyLearningListData,
  MyLearningQuery,
} from './types'

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

export async function getLearningDashboard(): Promise<LearningDashboardData> {
  const response = await apiClient.get<ApiEnvelope<LearningDashboardData>>('/me/learning/dashboard')
  return unwrapData(response.data)
}

export async function getMyLearning(query: MyLearningQuery = {}): Promise<MyLearningListData> {
  const params = new URLSearchParams()
  if (query.tab) params.set('tab', query.tab)
  if (query.keyword?.trim()) params.set('keyword', query.keyword.trim())
  if (query.categoryId) params.set('categoryId', query.categoryId)
  if (query.sort) params.set('sort', query.sort)
  if (query.page) params.set('page', String(query.page))
  if (query.pageSize) params.set('pageSize', String(query.pageSize))
  const response = await apiClient.get<ApiEnvelope<MyLearningListData>>('/me/learning/courses', { params })
  const data = unwrapData(response.data)
  if (!data || !Array.isArray(data.items)) throw new ApiError('学习列表响应格式不正确', 'INVALID_RESPONSE')
  return data
}
