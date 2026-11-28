import MockAdapter from 'axios-mock-adapter'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import {
  completeUpload,
  initializeUpload,
  MediaUploadError,
  uploadToMinio,
} from '@/api/media/upload'
import type { UploadData } from '@/api/media/types'

const mock = new MockAdapter(apiClient)

class FakeXHR {
  static instances: FakeXHR[] = []
  upload: { onprogress: ((event: ProgressEvent) => void) | null } = { onprogress: null }
  withCredentials = true
  status = 0
  method = ''
  url = ''
  body: FormData | null = null
  onload: (() => void) | null = null
  onerror: (() => void) | null = null
  onabort: (() => void) | null = null

  constructor() {
    FakeXHR.instances.push(this)
  }

  open(method: string, url: string): void {
    this.method = method
    this.url = url
  }

  send(body: FormData): void {
    this.body = body
  }

  respond(status: number): void {
    this.status = status
    this.onload?.()
  }
}

const UPLOAD: UploadData = {
  videoId: '10000000-0000-4000-8000-000000000001',
  uploadId: '10000000-0000-4000-8000-000000000001',
  status: 'UPLOADING',
  uploadUrl: 'http://minio-public.test/elp-media',
  uploadMethod: 'POST',
  fileField: 'file',
  expiresAt: '2026-11-28T10:00:00Z',
  formFields: {
    key: 'raw/lecturer/video/lesson.mp4',
    'Content-Type': 'video/mp4',
    policy: 'policy-value',
    'x-amz-algorithm': 'AWS4-HMAC-SHA256',
    'x-amz-credential': 'credential',
    'x-amz-date': '20261128T000000Z',
    'x-amz-signature': 'signature',
  },
  minSizeBytes: 1,
  maxSizeBytes: 2_147_483_648,
  quotaBytes: 10_737_418_240,
  usedBytes: 1024,
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  FakeXHR.instances = []
  vi.stubGlobal('XMLHttpRequest', FakeXHR)
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('media upload API', () => {
  it('initializes with a fresh idempotency key', async () => {
    mock.onPost('/management/courses/course-1/videos/uploads').reply(201, {
      code: 'OK',
      message: 'success',
      data: UPLOAD,
      requestId: 'req_upload',
    })

    const result = await initializeUpload('course-1', {
      chapterId: 'chapter-1',
      title: '视频',
      fileName: 'lesson.mp4',
      sizeBytes: 1024,
      contentType: 'video/mp4',
    })

    expect(result.videoId).toBe(UPLOAD.videoId)
    const request = mock.history.post[0]
    const headers = request?.headers as Record<string, unknown>
    expect(headers['Idempotency-Key']).toEqual(expect.any(String))
  })

  it('confirms upload without requiring an idempotency key', async () => {
    mock.onPost('/management/courses/course-1/videos/video-1/upload-complete').reply(202, {
      code: 'OK',
      message: 'success',
      data: { video: {}, status: 'PROCESSING', quotaBytes: 1024, usedBytes: 1024 },
      requestId: 'req_complete',
    })

    const result = await completeUpload('course-1', 'video-1', 'upload-1')
    expect(result.status).toBe('PROCESSING')
    expect(JSON.parse(String(mock.history.post[0]?.data))).toEqual({ uploadId: 'upload-1' })
    const headers = mock.history.post[0]?.headers as Record<string, unknown>
    expect(headers['Idempotency-Key']).toBeUndefined()
  })
})

describe('MinIO FormData upload', () => {
  it('keeps fields unchanged, appends the file last and omits credentials', async () => {
    const file = new File(['video'], 'lesson.mp4', { type: 'video/mp4' })
    const progress = vi.fn()
    const pending = uploadToMinio(UPLOAD, file, progress)
    const xhr = FakeXHR.instances[0]
    expect(xhr).toBeDefined()
    if (!xhr) throw new Error('missing XHR')

    expect(xhr.method).toBe('POST')
    expect(xhr.url).toBe(UPLOAD.uploadUrl)
    expect(xhr.withCredentials).toBe(false)
    const entries = Array.from(xhr.body?.entries() ?? [])
    expect(entries.slice(0, -1).map(([key, value]) => [key, value])).toEqual(
      Object.entries(UPLOAD.formFields),
    )
    expect(entries.at(-1)?.[0]).toBe('file')
    expect(entries.at(-1)?.[1]).toBe(file)

    xhr.upload.onprogress?.({ loaded: 50, total: 100 } as ProgressEvent)
    expect(progress).toHaveBeenCalledTimes(1)
    xhr.respond(200)
    await expect(pending).resolves.toBeUndefined()
  })

  it.each([
    [413, 'UPLOAD_TOO_LARGE'],
    [415, 'UNSUPPORTED_MEDIA_TYPE'],
    [403, 'UPLOAD_URL_EXPIRED'],
    [0, 'NETWORK_ERROR'],
  ])('maps HTTP %s to %s', async (status, code) => {
    const file = new File(['video'], 'lesson.mp4', { type: 'video/mp4' })
    const pending = uploadToMinio(UPLOAD, file, vi.fn())
    const xhr = FakeXHR.instances[0]
    if (!xhr) throw new Error('missing XHR')
    xhr.respond(status)
    await expect(pending).rejects.toMatchObject<Partial<MediaUploadError>>({ code })
  })
})
