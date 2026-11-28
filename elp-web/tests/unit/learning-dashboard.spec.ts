import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createPinia, setActivePinia } from 'pinia'
import { createApp, h, type Component, type VNode } from 'vue'
import { createMemoryHistory } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { clearAuthMemory } from '@/api/auth/auth'
import { apiClient, clearCsrfToken } from '@/api/client'
import { getMyLearning } from '@/api/learning/dashboard'
import type { LearningDashboardData, MyLearningItem } from '@/api/learning/types'
import DashboardView from '@/pages/employee/DashboardView.vue'
import MyLearningView from '@/pages/employee/MyLearningView.vue'
import { createAppRouter } from '@/router'
import { useUserStore } from '@/stores/user'
import type { UserSummary } from '@/stores/user'

const mock = new MockAdapter(apiClient)
const COURSE_ID = '10000000-0000-4000-8000-000000000001'

const ITEM: MyLearningItem = {
  courseId: COURSE_ID,
  courseTitle: '学习课程',
  cover: { status: 'PENDING', url: '/api/v1/files/course-covers/placeholder' },
  lecturer: { id: 'lecturer-1', displayName: '示例讲师' },
  category: { id: 'category-1', name: '技术基础' },
  sensitivity: 'NORMAL',
  status: 'IN_PROGRESS',
  completedVideoCount: 1,
  totalVideoCount: 2,
  lastLearnedAt: '2026-11-28T00:00:00Z',
  nextVideoId: 'video-2',
  action: 'CONTINUE',
  learningAssist: { status: 'PENDING' },
}

const DASHBOARD: LearningDashboardData = {
  user: { displayName: '示例员工' },
  summary: { learningCourseCount: 1, completedCourseCount: 0, completedVideoCount: 1 },
  continueLearning: {
    courseId: COURSE_ID,
    courseTitle: ITEM.courseTitle,
    cover: ITEM.cover,
    videoId: 'video-2',
    videoTitle: '视频二',
    lastPositionSec: 120,
    action: 'CONTINUE',
  },
  recentCourses: [ITEM],
}

function envelope<T>(data: T) {
  return { code: 'OK', message: 'success', data, requestId: 'req_learning' }
}

function summary(): UserSummary {
  return {
    id: 'employee-1',
    username: 'employee',
    displayName: '示例员工',
    roles: [{ code: 'employee', name: '员工' }],
    permissions: ['profile:self', 'course:learn'],
    mustChangePassword: false,
    version: 1,
    homePath: '/employee/dashboard',
    status: 'ENABLED',
  }
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null
let router: ReturnType<typeof createAppRouter> | null = null

async function openPage(component: Component, initial: string): Promise<HTMLElement> {
  host = document.createElement('div')
  document.body.appendChild(host)
  const pinia = createPinia()
  setActivePinia(pinia)
  useUserStore().setSession({ user: summary(), csrfToken: 'session-token' })
  router = createAppRouter(createMemoryHistory())
  app = createApp({ render: (): VNode => h(component) })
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

describe('learning dashboard UI', () => {
  it('shows an empty state and course-center guidance without records', async () => {
    mock.onGet('/me/learning/dashboard').reply(200, envelope({
      ...DASHBOARD,
      summary: { learningCourseCount: 0, completedCourseCount: 0, completedVideoCount: 0 },
      continueLearning: null,
      recentCourses: [],
    }))
    const root = await openPage(DashboardView, '/employee/dashboard')
    await waitStatus('学习工作台已加载')
    expect(root.textContent).toContain('还没有学习记录')
    expect(root.textContent).toContain('前往课程中心')
    expect(root.textContent).not.toMatch(/progressPercent|completionRate|完成百分比/)
  })

  it('shows continue learning and recent courses with server counts', async () => {
    mock.onGet('/me/learning/dashboard').reply(200, envelope(DASHBOARD))
    const root = await openPage(DashboardView, '/employee/dashboard')
    await waitStatus('学习工作台已加载')
    expect(root.textContent).toContain('继续学习')
    expect(root.textContent).toContain('视频二')
    expect(root.textContent).toContain('已完成视频 1 / 有效视频 2')
    expect(root.textContent).toContain('最近学习')
  })

  it('shows review action when the candidate course is completed', async () => {
    mock.onGet('/me/learning/dashboard').reply(200, envelope({
      ...DASHBOARD,
      continueLearning: { ...DASHBOARD.continueLearning!, action: 'REVIEW' },
      recentCourses: [{ ...ITEM, status: 'COMPLETED', action: 'REVIEW' }],
    }))
    const root = await openPage(DashboardView, '/employee/dashboard')
    await waitStatus('学习工作台已加载')
    expect(root.textContent).toContain('复习课程')
  })
})

describe('my learning UI', () => {
  it('loads the learning tab and serializes filters', async () => {
    mock.onGet('/categories').reply(200, envelope([ITEM.category]))
    mock.onGet('/me/learning/courses').reply(200, envelope({ items: [ITEM], total: 1, page: 1, pageSize: 20, totalPages: 1 }))
    const root = await openPage(MyLearningView, '/my-learning')
    await waitStatus('共 1 门课程')
    expect(root.textContent).toContain('学习课程')
    expect(root.textContent).toContain('继续学习')
    expect(root.textContent).not.toMatch(/必修任务|截止日期|完成百分比/)

    const request = mock.history.get.find((entry) => entry.url === '/me/learning/courses')
    expect(Object.fromEntries(request?.params ?? [])).toMatchObject({ tab: 'learning', page: '1' })
  })

  it('switches to the completed tab', async () => {
    mock.onGet('/categories').reply(200, envelope([ITEM.category]))
    mock.onGet('/me/learning/courses').reply(200, envelope({ items: [], total: 0, page: 1, pageSize: 20, totalPages: 0 }))
    const root = await openPage(MyLearningView, '/my-learning')
    await waitStatus('共 0 门课程')
    const completed = [...root.querySelectorAll('label')].find((label) => label.textContent?.includes('已完成'))
    const radio = completed?.querySelector('input')
    radio?.click()
    await until(() => mock.history.get.filter((entry) => entry.url === '/me/learning/courses').length === 2, () => 'tab not reloaded')
    const request = mock.history.get.filter((entry) => entry.url === '/me/learning/courses')[1]
    expect(Object.fromEntries(request?.params ?? [])).toMatchObject({ tab: 'completed' })
  })

  it('API rejects invalid tab values through backend validation', async () => {
    mock.onGet('/me/learning/courses').reply(400, { code: 'VALIDATION_ERROR', message: 'invalid', data: null })
    await expect(getMyLearning({ tab: 'learning' })).rejects.toMatchObject({ code: 'VALIDATION_ERROR' })
  })
})
