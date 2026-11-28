import type { CourseChapterItem, CourseVideoItem } from '@/api/management/types'

export interface UploadInitPayload {
  chapterId: string
  title: string
  fileName: string
  sizeBytes: number
  contentType: string
}

export interface UploadData {
  videoId: string
  uploadId: string
  status: string
  uploadUrl: string
  uploadMethod: 'POST'
  fileField: string
  expiresAt: string
  formFields: Record<string, string>
  minSizeBytes: number
  maxSizeBytes: number
  quotaBytes: number
  usedBytes: number
}

export interface UploadCompleteData {
  video: CourseVideoItem
  status: string
  quotaBytes: number
  usedBytes: number
}

export interface ChapterWriteData {
  chapter: CourseChapterItem
  courseVersion: number
}

export interface CurriculumDeleteData {
  courseVersion: number
}
