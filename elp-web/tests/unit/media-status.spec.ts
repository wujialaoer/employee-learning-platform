import MockAdapter from 'axios-mock-adapter'
import { createApp, h, nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import CourseCoverImage from '@/components/course/CourseCoverImage.vue'
import VideoProcessingStatus from '@/components/course/VideoProcessingStatus.vue'
import { getVideoStatus } from '@/api/media/status'

const mock = new MockAdapter(apiClient)
const STATUS_URL = '/management/courses/course-1/videos/video-1'

function video(status: 'UPLOADING' | 'PROCESSING' | 'READY' | 'FAILED') {
  return {
    id: 'video-1',
    chapterId: 'chapter-1',
    title: '视频',
    fileName: 'video.mp4',
    sizeBytes: 1024,
    durationSec: status === 'READY' ? 60 : null,
    width: status === 'READY' ? 1280 : null,
    height: status === 'READY' ? 720 : null,
    status,
    enabled: true,
    sortOrder: 1,
    version: 0,
    failureReason: status === 'FAILED' ? '处理失败' : null,
  }
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null

function mount(component: any, props: Record<string, unknown>): HTMLElement {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(component, props) })
  app.mount(host)
  return host
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  vi.useFakeTimers()
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  vi.useRealTimers()
})

describe('media status API', () => {
  it('reads the management video status endpoint', async () => {
    mock.onGet(STATUS_URL).reply(200, { code: 'OK', message: 'success', data: video('READY'), requestId: 'req_status' })
    await expect(getVideoStatus('course-1', 'video-1')).resolves.toMatchObject({ status: 'READY' })
  })
})

describe('VideoProcessingStatus', () => {
  it('polls with backoff and stops at READY', async () => {
    mock.onGet(STATUS_URL).replyOnce(200, { code: 'OK', message: 'success', data: video('PROCESSING'), requestId: 'req_1' })
    mock.onGet(STATUS_URL).reply(200, { code: 'OK', message: 'success', data: video('READY'), requestId: 'req_2' })
    const root = mount(VideoProcessingStatus, { courseId: 'course-1', videoId: 'video-1' })

    await vi.advanceTimersByTimeAsync(0)
    expect(root.textContent).toContain('PROCESSING')
    await vi.advanceTimersByTimeAsync(2000)
    expect(root.textContent).toContain('READY')
    expect(root.textContent).toContain('1280×720')
    await vi.advanceTimersByTimeAsync(60000)
    expect(mock.history.get).toHaveLength(2)
  })

  it('clears pending polling when unmounted', async () => {
    mock.onGet(STATUS_URL).reply(200, { code: 'OK', message: 'success', data: video('PROCESSING'), requestId: 'req_1' })
    mount(VideoProcessingStatus, { courseId: 'course-1', videoId: 'video-1' })
    await vi.advanceTimersByTimeAsync(0)
    app?.unmount()
    app = null
    await vi.advanceTimersByTimeAsync(60000)
    expect(mock.history.get).toHaveLength(1)
  })
})

describe('CourseCoverImage', () => {
  it('falls back to the station placeholder on cover failure', async () => {
    const root = mount(CourseCoverImage, {
      cover: { status: 'READY', url: '/api/v1/files/course-covers/cov_old' },
      alt: '测试封面',
    })
    const image = root.querySelector('img')
    expect(image?.getAttribute('alt')).toBe('测试封面')
    image?.dispatchEvent(new Event('error'))
    await nextTick()
    expect(image?.getAttribute('src')).toBe('/api/v1/files/course-covers/placeholder')
    image?.dispatchEvent(new Event('error'))
    await nextTick()
    expect(root.textContent).toContain('暂无封面')
  })
})
