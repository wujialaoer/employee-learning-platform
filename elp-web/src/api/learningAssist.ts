import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'
import type { LearningAssistData } from './learning-assist-types'

export async function getLearningAssist(courseId: string): Promise<LearningAssistData> {
  const response = await apiClient.get<ApiEnvelope<LearningAssistData>>(
    `/courses/${courseId}/learning-assist`,
  )
  const data = response.data?.data
  if (!data || typeof data.status !== 'string') {
    throw new ApiError('学习辅助响应格式不正确', 'INVALID_RESPONSE')
  }
  return data
}
