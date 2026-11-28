import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

import type { LecturerDashboardData } from './types'

const DASHBOARD_PATH = '/management/dashboard'

export async function getLecturerDashboard(): Promise<LecturerDashboardData> {
  const response = await apiClient.get<ApiEnvelope<LecturerDashboardData>>(DASHBOARD_PATH)
  const data = response.data?.data
  if (!data || !data.summary || !Array.isArray(data.recentCourses)) {
    throw new ApiError('教学工作台响应格式不正确', 'INVALID_RESPONSE')
  }
  return data
}
