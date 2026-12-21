import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createPinia, setActivePinia } from 'pinia'
import { createApp, h, nextTick, type Component, type VNode } from 'vue'
import { createMemoryHistory } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { clearAuthMemory } from '@/api/auth/auth'
import { apiClient, clearCsrfToken } from '@/api/client'
import { getCourseCatalog } from '@/api/courses/catalog'
import type { CourseCatalogItem, CourseDetailData } from '@/api/courses/types'
import CourseCard from '@/components/course/CourseCard.vue'
import CourseCenterView from '@/pages/courses/CourseCenterView.vue'
import CourseDetailView from '@/pages/courses/CourseDetailView.vue'
import { createAppRouter } from '@/router'
import { useUserStore } from '@/stores/user'
import type { UserSummary } from '@/stores/user'

const mock = new MockAdapter(apiClient)
const COURSE_ID = '10000000-0000-4000-8000-000000000001'

const COURSE: CourseCatalogItem = {
  id: COURSE_ID,
  title: 'Python 入门',
  sensitivity: 'NORMAL',
  summary: '课程简介',
  category: { id: 'category-1', name: '技术基础' },
  lecturer: { id: 'lecturer-1', displayName: '示例讲师' },
  cover: { status: 'PENDING', url: '/api/v1/files/course-covers/placeholder' },
  videoCount: 2,
  totalDurationSec: 1200,
  learnerCount: 5,
  averageRating: 4.5,
  ratingCount: 2,
  quizEnabled: false,
  learning: {
    status: 'IN_PROGRESS',
    completedVideoCount: 1,
    totalVideoCount: 2,
    lastLearnedAt: '2026-11-28T00:00:00Z',
    nextVideoId: 'video-2',
    action: 'CONTINUE',
  },
  learningAssist: { status: 'PENDING' },
  capabilities: { canLearn: true, canViewDetail: true, canRate: true, canComment: true, canTakeQuiz: false },
}

const DETAIL: CourseDetailData = {
  course: {
    id: COURSE_ID,
    title: COURSE.title,
    sensitivity: 'NORMAL',
    summary: COURSE.summary,
    category: COURSE.category,
    lecturer: COURSE.lecturer,
    cover: COURSE.cover,
    videoCount: 2,
    totalDurationSec: 1200,
    learnerCount: 5,
    averageRating: 4.5,
    ratingCount: 2,
    publishedAt: '2026-11-01T00:00:00Z',
  },
  learning: COURSE.learning,
  chapters: [
    {
      id: 'chapter-1',
      title: '第一章',
      sortOrder: 1,
      videos: [
        { id: 'video-1', title: '视频一', durationSec: 600, sortOrder: 1, status: 'COMPLETED', lastPositionSec: 600 },
        { id: 'video-2', title: '视频二', durationSec: 600, sortOrder: 2, status: 'IN_PROGRESS', lastPositionSec: 120 },
      ],
    },
  ],
  quiz: null,
  learningAssist: { status: 'PENDING' },
  viewerCapabilities: { canLearn: true, canRate: true, canComment: true, canReplyComments: true, canTakeQuiz: false, canManageCourse: false },
}

function envelope<T>(data: T) {
  return { code: 'OK', message: 'success', data, requestId: 'req_catalog' }
}

function summary(): UserSummary {
  return {
    id: 'employee-1',
    username: 'employee',
    displayName: '示例员工',
    roles: [{ code: 'employee', name: '员工' }],
    permissions: ['profile:self', 'course:learn', 'review:create'],
    mustChangePassword: false,
    version: 1,
    homePath: '/employee/dashboard',
    status: 'ENABLED',
  }
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null
let router: ReturnType<typeof createAppRouter> | null = null

async function openPage(
  component: Component,
  initial: string,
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

describe('course catalog API', () => {
  it('serializes filters and pagination', async () => {
    mock.onGet('/courses').reply(200, envelope({ items: [], total: 0, page: 2, pageSize: 20, totalPages: 0 }))
    await getCourseCatalog({ keyword: 'Python', categoryId: 'category-1', sort: 'rating', page: 2, pageSize: 20 })
    expect(Object.fromEntries(mock.history.get[0]?.params ?? [])).toEqual({
      keyword: 'Python',
      categoryId: 'category-1',
      sort: 'rating',
      page: '2',
      pageSize: '20',
    })
  })
})

describe('course center and detail', () => {
  it('renders course cards, counts and the continue action without percentages', async () => {
    mock.onGet('/categories').reply(200, envelope([COURSE.category]))
    mock.onGet('/courses').reply(200, envelope({ items: [COURSE], total: 1, page: 1, pageSize: 20, totalPages: 1 }))
    const root = await openPage(CourseCenterView, '/courses')
    await waitStatus('共 1 门课程')

    expect(root.querySelectorAll('.page-heading')).toHaveLength(1)
    expect(root.querySelector('.filter-panel.ui-card')).not.toBeNull()
    expect(root.querySelector('.table-pagination')).not.toBeNull()
    expect(root.textContent).toContain('Python 入门')
    expect(root.textContent).toContain('继续学习')
    expect(root.textContent).toContain('已完成视频 1 / 有效视频 2')
    expect(root.textContent).not.toMatch(/progressPercent|completionRate|完成百分比/)
    expect(root.textContent).not.toContain('测验')
  })

  it('renders enabled directory statuses and hides management actions for visitors', async () => {
    mock.onGet(`/courses/${COURSE_ID}`).reply(200, envelope(DETAIL))
    const root = await openPage(CourseDetailView, `/courses/${COURSE_ID}`)
    await waitStatus('课程详情已加载')

    expect(root.querySelector('#course-title')?.textContent).toBe('Python 入门')
    expect(root.querySelector('.detail-toolbar')).toBeNull()
    expect(root.querySelector('.course-overview')).not.toBeNull()
    expect(root.querySelector('.feedback-stack .rating-panel')).toBeNull()
    expect(root.querySelector('.feedback-stack .comments-panel')).not.toBeNull()
    expect(root.textContent).toContain('第一章')
    expect(root.textContent).toContain('视频二')
    expect(root.textContent).toContain('学习中')
    expect(root.textContent).toContain('继续学习')
    expect(root.textContent).not.toMatch(/编辑课程|审核|下架|回复评论|测验/)
  })

  it('ignores a stale detail response after the route changes and keeps the latest request loading', async () => {
    const latestCourseId = '10000000-0000-4000-8000-000000000002'
    let resolveStale!: (response: [number, unknown]) => void
    let resolveLatest!: (response: [number, unknown]) => void
    mock.onGet(`/courses/${COURSE_ID}`).reply(() => new Promise<[number, unknown]>((resolve) => {
      resolveStale = resolve
    }))
    mock.onGet(`/courses/${latestCourseId}`).reply(() => new Promise<[number, unknown]>((resolve) => {
      resolveLatest = resolve
    }))
    const root = await openPage(CourseDetailView, `/courses/${COURSE_ID}`)
    await until(() => mock.history.get.length === 1, () => 'missing initial detail request')

    await router?.push(`/courses/${latestCourseId}`)
    await until(() => mock.history.get.length === 2, () => 'missing latest detail request')
    resolveStale([200, envelope(DETAIL)])
    await new Promise((resolve) => setTimeout(resolve, 0))
    await nextTick()

    expect(statusText()).toContain('正在加载课程详情')
    expect(root.querySelector('.el-skeleton')).not.toBeNull()
    expect(root.textContent).not.toContain('Python 入门')

    resolveLatest([200, envelope({
      ...DETAIL,
      course: { ...DETAIL.course, id: latestCourseId, title: '最新课程' },
    })])
    await waitStatus('课程详情已加载')
    expect(root.textContent).toContain('最新课程')
    expect(root.textContent).not.toContain('Python 入门')
  })

  it('keeps the selected video when starting learning from the detail page', async () => {
    mock.onGet(`/courses/${COURSE_ID}`).reply(200, envelope(DETAIL))
    const root = await openPage(CourseDetailView, `/courses/${COURSE_ID}`)
    await waitStatus('课程详情已加载')
    const firstVideo = [...root.querySelectorAll<HTMLButtonElement>('.video-row')]
      .find((button) => button.textContent?.includes('视频一'))
    firstVideo?.click()
    await nextTick()
    const start = [...root.querySelectorAll<HTMLButtonElement>('button')]
      .find((button) => button.textContent?.trim() === '继续学习')
    start?.click()
    await until(
      () => router?.currentRoute.value.path === `/courses/${COURSE_ID}/learn`,
      () => router?.currentRoute.value.fullPath ?? '',
    )
    expect(router?.currentRoute.value.query.video).toBe('video-1')
  })

  it('shows the optional quiz entry only when configured and the viewer can take it', async () => {
    const quiz = { title: '课程测验', questionCount: 2, totalScore: 20 }
    const cases = [
      { quiz: null, canTakeQuiz: true, sensitivity: 'NORMAL' as const, visible: false },
      { quiz, canTakeQuiz: false, sensitivity: 'NORMAL' as const, visible: false },
      { quiz, canTakeQuiz: true, sensitivity: 'NORMAL' as const, visible: true },
      { quiz, canTakeQuiz: true, sensitivity: 'SENSITIVE' as const, visible: true },
    ]
    for (const item of cases) {
      mock.resetHandlers()
      mock.onGet(`/courses/${COURSE_ID}`).reply(200, envelope({
        ...DETAIL,
        quiz: item.quiz,
        course: { ...DETAIL.course, sensitivity: item.sensitivity },
        viewerCapabilities: { ...DETAIL.viewerCapabilities, canTakeQuiz: item.canTakeQuiz },
      }))
      const root = await openPage(CourseDetailView, `/courses/${COURSE_ID}`)
      await waitStatus('课程详情已加载')
      expect(root.textContent?.includes('课程测验（选做）')).toBe(item.visible)
      app?.unmount()
      host?.remove()
      app = null
      host = null
      router = null
    }
  })

  it('does not expose an assist entry for sensitive courses', async () => {
    mock.onGet(`/courses/${COURSE_ID}`).reply(200, envelope({
      ...DETAIL,
      course: { ...DETAIL.course, sensitivity: 'SENSITIVE' },
      learningAssist: { status: 'DISABLED' },
    }))
    const root = await openPage(CourseDetailView, `/courses/${COURSE_ID}`)
    await waitStatus('课程详情已加载')
    expect(root.textContent).toContain('敏感课程已禁用学习辅助和 AI 生成入口')
    expect(root.textContent).not.toMatch(/打开学习辅助|AI 问答|生成摘要/)
  })

  it('falls back to a placeholder when the cover fails', async () => {
    const root = await openPage(CourseCard, '/courses', { course: COURSE })
    const image = root.querySelector('img')
    expect(image).not.toBeNull()
    image?.dispatchEvent(new Event('error'))
    await nextTick()
    expect(root.textContent).toContain('暂无封面')
  })
})
