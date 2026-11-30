import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createPinia, setActivePinia } from 'pinia'
import { createApp, h, type Component, type VNode } from 'vue'
import { createMemoryHistory } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { clearAuthMemory } from '@/api/auth/auth'
import { apiClient, clearCsrfToken } from '@/api/client'
import { previewStreamUrl, type CoursePreviewData } from '@/api/management/preview'
import CoursePreviewHeader from '@/components/course/CoursePreviewHeader.vue'
import CoursePreviewView from '@/pages/lecturer/CoursePreviewView.vue'
import { createAppRouter } from '@/router'
import { useUserStore } from '@/stores/user'
import type { UserSummary } from '@/stores/user'

const mock = new MockAdapter(apiClient)
const COURSE_ID = '10000000-0000-4000-8000-000000000001'
const PREVIEW_URL = `/management/courses/${COURSE_ID}/preview`

const PREVIEW: CoursePreviewData = {
  id: COURSE_ID,
  title: '预览课程',
  categoryId: '20000000-0000-4000-8000-000000000001',
  category: { id: '20000000-0000-4000-8000-000000000001', name: '技术基础', enabled: true },
  summary: '课程简介',
  sensitivity: 'NORMAL',
  status: 'DRAFT',
  version: 0,
  lecturer: { id: '10000000-0000-4000-8000-000000000002', displayName: '示例讲师' },
  cover: { status: 'PENDING', url: '/api/v1/files/course-covers/placeholder' },
  chapters: [{ id: 'chapter-1', title: '第一章', sortOrder: 1, enabled: true, version: 0 }],
  videos: [
    {
      id: 'video-1',
      chapterId: 'chapter-1',
      title: '视频一',
      fileName: 'video-1.mp4',
      sizeBytes: 1024,
      durationSec: 60,
      width: 1280,
      height: 720,
      status: 'READY',
      enabled: true,
      sortOrder: 1,
      version: 0,
      failureReason: null,
    },
  ],
  learningAssist: { status: 'PENDING' },
  auditRecords: [],
  rejectionReason: null,
  capabilities: {
    canEdit: true,
    canSubmit: false,
    canPreview: true,
    canViewStats: true,
    canManageQuiz: false,
  },
  validVideoCount: 1,
  completedVideoRecordCount: 0,
  visibleToLearner: false,
  submittedAt: null,
  reviewedAt: null,
  publishedAt: null,
}

function envelope<T>(data: T) {
  return { code: 'OK', message: 'success', data, requestId: 'req_test_preview' }
}

function failure(code: string) {
  return { code, message: '请求失败', data: null, requestId: 'req_test_preview_fail' }
}

function summary(): UserSummary {
  return {
    id: '10000000-0000-4000-8000-000000000002',
    username: 'lecturer',
    displayName: '示例讲师',
    roles: [{ code: 'lecturer', name: '讲师' }],
    permissions: ['profile:self', 'course:manage:own', 'course:create'],
    mustChangePassword: false,
    version: 1,
    homePath: '/lecturer/dashboard',
    status: 'ENABLED',
  }
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null
let router: ReturnType<typeof createAppRouter> | null = null

async function openPage(
  component: Component,
  initial = `/lecturer/courses/${COURSE_ID}/preview`,
  props: Record<string, unknown> = {},
): Promise<HTMLElement> {
  host = document.createElement('div')
  document.body.appendChild(host)
  const pinia = createPinia()
  setActivePinia(pinia)
  useUserStore().setSession({ user: summary(), csrfToken: 'session-token' })
  router = createAppRouter(createMemoryHistory())
  app = createApp({ render: (): VNode => h(component, props) })
  app.use(pinia)
  app.use(router)
  app.use(ElementPlus)
  await router.push(initial)
  await router.isReady()
  app.mount(host)
  return host
}

function statusText(): string {
  return host?.querySelector('[role="status"][aria-live="polite"]')?.textContent ?? ''
}

async function until(check: () => boolean, describeState: () => string): Promise<void> {
  await vi.waitFor(
    () => {
      if (!check()) throw new Error(describeState())
    },
    { timeout: 3_000, interval: 20 },
  )
}

const waitStatus = (fragment: string) =>
  until(() => statusText().includes(fragment), () => `status: ${statusText()}`)

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  clearAuthMemory()
  clearCsrfToken()
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  router = null
  document.body.innerHTML = ''
})

describe('course preview', () => {
  it('uses the preview stream and never calls learning or progress endpoints', async () => {
    mock.onGet(PREVIEW_URL).reply(200, envelope(PREVIEW))
    const root = await openPage(CoursePreviewView)
    await waitStatus('课程预览已加载')

    expect(root.textContent).toContain('预览课程')
    expect(root.textContent).toContain('第一章')
    expect(root.querySelector('.page-heading h1')?.textContent).toBe('预览课程')
    expect(root.querySelector('.preview-hero .preview-header')).not.toBeNull()
    const video = root.querySelector('video')
    expect(video?.getAttribute('src')).toBe(`/api/v1/management/courses/${COURSE_ID}/videos/video-1/preview-stream`)
    expect(video?.getAttribute('aria-label')).toBe('预览视频：视频一')
    const requested = mock.history.get.map((entry) => entry.url)
    expect(requested).toEqual([PREVIEW_URL])
    expect(requested.some((url) => /learning-sessions|progress|statistics|comments|rating/.test(url))).toBe(false)
  })

  it('shows a clear state for a non-ready video instead of a player', async () => {
    mock.onGet(PREVIEW_URL).reply(200, envelope({
      ...PREVIEW,
      videos: [{ ...PREVIEW.videos[0], status: 'PROCESSING', durationSec: null, width: null, height: null }],
    }))
    const root = await openPage(CoursePreviewView)
    await waitStatus('课程预览已加载')

    expect(root.textContent).toContain('视频当前状态为 PROCESSING')
    expect(root.querySelector('video')).toBeNull()
  })

  it('falls back to a placeholder when the cover fails to load', async () => {
    const root = await openPage(CoursePreviewHeader, `/lecturer/courses/${COURSE_ID}/preview`, { preview: PREVIEW })
    const image = root.querySelector('img')
    expect(image).not.toBeNull()
    image?.dispatchEvent(new Event('error'))
    await vi.waitFor(() => expect(root.textContent).toContain('暂无封面'))
  })

  it('routes hidden or forbidden previews to the matching status page', async () => {
    mock.onGet(PREVIEW_URL).reply(404, failure('COURSE_NOT_FOUND'))
    await openPage(CoursePreviewView)
    await until(
      () => router?.currentRoute.value.path === '/404',
      () => `route=${router?.currentRoute.value.fullPath}; status=${statusText()}; gets=${mock.history.get.map((entry) => entry.url).join(',')}`,
    )
  })

  it('builds the management preview stream URL', () => {
    expect(previewStreamUrl(COURSE_ID, 'video-1')).toBe(
      `/api/v1/management/courses/${COURSE_ID}/videos/video-1/preview-stream`,
    )
  })
})
