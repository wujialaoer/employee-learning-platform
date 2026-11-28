import { apiClient } from './client'
import type { ApiEnvelope, HealthData } from './types'

export async function getHealth(): Promise<HealthData> {
  const response = await apiClient.get<ApiEnvelope<HealthData>>('/health')
  return response.data.data
}
