import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'
import type {
  StatisticsOverviewData,
  StatisticsQuery,
  StatisticsTrendData,
} from './types'

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

function appendQuery(params: URLSearchParams, query: StatisticsQuery): void {
  if (query.dateFrom) params.set('dateFrom', query.dateFrom)
  if (query.dateTo) params.set('dateTo', query.dateTo)
  if (query.courseId) params.set('courseId', query.courseId)
  if (query.categoryId) params.set('categoryId', query.categoryId)
  if (query.lecturerId) params.set('lecturerId', query.lecturerId)
}

export async function getStatisticsOverview(query: StatisticsQuery = {}): Promise<StatisticsOverviewData> {
  const params = new URLSearchParams()
  appendQuery(params, query)
  const response = await apiClient.get<ApiEnvelope<StatisticsOverviewData>>(
    '/management/statistics/overview',
    { params },
  )
  const data = unwrapData(response.data)
  if (!data?.metrics || !Array.isArray(data.courseRankings)) {
    throw new ApiError('统计概况响应格式不正确', 'INVALID_RESPONSE')
  }
  return data
}

export async function getStatisticsTrends(query: StatisticsQuery = {}): Promise<StatisticsTrendData> {
  const params = new URLSearchParams()
  appendQuery(params, query)
  params.set('interval', 'day')
  const response = await apiClient.get<ApiEnvelope<StatisticsTrendData>>(
    '/management/statistics/trends',
    { params },
  )
  const data = unwrapData(response.data)
  if (!Array.isArray(data?.items)) throw new ApiError('统计趋势响应格式不正确', 'INVALID_RESPONSE')
  return data
}
