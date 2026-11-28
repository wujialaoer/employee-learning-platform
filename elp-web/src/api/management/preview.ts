import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

import type {
  CategoryRef,
  CourseCapabilities,
  CourseCoverData,
  CourseLearningAssistData,
  CourseStatus,
  CourseVideoItem,
  LecturerRef,
} from '@/api/management/types'

export interface PreviewChapter {
  id: string
  title: string
  sortOrder: number
  enabled: boolean
  version: number
}

export interface PreviewAuditRecord {
  id: string
  action: 'SUBMIT' | 'APPROVE' | 'REJECT' | 'OFFLINE' | 'REPUBLISH' | 'EDIT'
  operator: LecturerRef
  fromStatus: CourseStatus | null
  toStatus: CourseStatus
  reason: string | null
  courseVersion: number
  createdAt: string
}

export interface CoursePreviewData {
  id: string
  title: string
  categoryId: string
  category: CategoryRef
  summary: string
  sensitivity: 'NORMAL' | 'SENSITIVE'
  status: CourseStatus
  version: number
  lecturer: LecturerRef
  cover: CourseCoverData
  chapters: PreviewChapter[]
  videos: CourseVideoItem[]
  learningAssist: CourseLearningAssistData
  auditRecords: PreviewAuditRecord[]
  rejectionReason: string | null
  capabilities: CourseCapabilities
  validVideoCount: number
  completedVideoRecordCount: number
  visibleToLearner: boolean
  submittedAt: string | null
  reviewedAt: string | null
  publishedAt: string | null
}

const PREVIEW_PATH = '/management/courses'

export async function getCoursePreview(courseId: string): Promise<CoursePreviewData> {
  const response = await apiClient.get<ApiEnvelope<CoursePreviewData>>(`${PREVIEW_PATH}/${courseId}/preview`)
  const data = response.data?.data
  if (!data || typeof data.id !== 'string' || !Array.isArray(data.chapters) || !Array.isArray(data.videos)) {
    throw new ApiError('课程预览响应格式不正确', 'INVALID_RESPONSE')
  }
  return data
}

export function previewStreamUrl(courseId: string, videoId: string): string {
  const baseUrl = import.meta.env.VITE_API_BASE_URL || '/api/v1'
  return `${baseUrl}${PREVIEW_PATH}/${courseId}/videos/${videoId}/preview-stream`
}
