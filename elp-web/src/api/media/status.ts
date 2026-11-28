import { ApiError, apiClient } from '@/api/client'
import type { CourseVideoItem } from '@/api/management/types'
import type { ApiEnvelope } from '@/api/types'

export async function getVideoStatus(
  courseId: string,
  videoId: string,
): Promise<CourseVideoItem> {
  const response = await apiClient.get<ApiEnvelope<CourseVideoItem>>(
    `/management/courses/${courseId}/videos/${videoId}`,
  )
  const data = response.data?.data
  if (!data || typeof data.id !== 'string') {
    throw new ApiError('视频状态响应格式不正确', 'INVALID_RESPONSE')
  }
  return data
}
