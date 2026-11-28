import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

import type {
  ChapterWriteData,
  CurriculumDeleteData,
  UploadCompleteData,
  UploadData,
  UploadInitPayload,
} from './types'

const UPLOADS_PATH = '/management/courses'

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

function newIdempotencyKey(): string {
  if (typeof globalThis.crypto?.randomUUID === 'function') return globalThis.crypto.randomUUID()
  return `upload-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

export async function initializeUpload(
  courseId: string,
  payload: UploadInitPayload,
): Promise<UploadData> {
  const response = await apiClient.post<ApiEnvelope<UploadData>>(
    `${UPLOADS_PATH}/${courseId}/videos/uploads`,
    payload,
    { headers: { 'Idempotency-Key': newIdempotencyKey() } },
  )
  return unwrapData(response.data)
}

export async function completeUpload(
  courseId: string,
  videoId: string,
  uploadId: string,
): Promise<UploadCompleteData> {
  const response = await apiClient.post<ApiEnvelope<UploadCompleteData>>(
    `${UPLOADS_PATH}/${courseId}/videos/${videoId}/upload-complete`,
    { uploadId },
  )
  return unwrapData(response.data)
}

export async function createChapter(
  courseId: string,
  payload: { title: string; sortOrder: number; enabled: boolean },
): Promise<ChapterWriteData> {
  const response = await apiClient.post<ApiEnvelope<ChapterWriteData>>(
    `${UPLOADS_PATH}/${courseId}/chapters`,
    payload,
  )
  return unwrapData(response.data)
}

export async function deleteChapter(
  courseId: string,
  chapterId: string,
): Promise<CurriculumDeleteData> {
  const response = await apiClient.delete<ApiEnvelope<CurriculumDeleteData>>(
    `${UPLOADS_PATH}/${courseId}/chapters/${chapterId}`,
  )
  return unwrapData(response.data)
}

export async function deleteVideo(
  courseId: string,
  videoId: string,
): Promise<CurriculumDeleteData> {
  const response = await apiClient.delete<ApiEnvelope<CurriculumDeleteData>>(
    `${UPLOADS_PATH}/${courseId}/videos/${videoId}`,
  )
  return unwrapData(response.data)
}

export class MediaUploadError extends Error {
  readonly code: string

  constructor(code: string, message: string) {
    super(message)
    this.name = 'MediaUploadError'
    this.code = code
  }
}

/** 浏览器直传 MinIO：原样字段、文件最后追加、无平台 Cookie/CSRF。 */
export function uploadToMinio(
  upload: UploadData,
  file: File,
  onProgress: (event: ProgressEvent) => void,
): Promise<void> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    const formData = new FormData()
    for (const [key, value] of Object.entries(upload.formFields)) {
      formData.append(key, value)
    }
    formData.append(upload.fileField, file)

    xhr.open(upload.uploadMethod, upload.uploadUrl)
    xhr.withCredentials = false
    xhr.upload.onprogress = onProgress
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve()
        return
      }
      const code =
        xhr.status === 413
          ? 'UPLOAD_TOO_LARGE'
          : xhr.status === 415
            ? 'UNSUPPORTED_MEDIA_TYPE'
            : xhr.status === 0
              ? 'NETWORK_ERROR'
              : 'UPLOAD_URL_EXPIRED'
      reject(new MediaUploadError(code, `MinIO upload failed with HTTP ${xhr.status}`))
    }
    xhr.onerror = () => reject(new MediaUploadError('NETWORK_ERROR', 'Network upload failed'))
    xhr.onabort = () => reject(new MediaUploadError('NETWORK_ERROR', 'Network upload aborted'))
    xhr.send(formData)
  })
}
