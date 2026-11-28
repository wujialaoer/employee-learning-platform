import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createApp, h, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import CourseAuditListView from '@/pages/admin/CourseAuditListView.vue'
import DashboardView from '@/pages/admin/DashboardView.vue'

const mock = new MockAdapter(apiClient)
const DASHBOARD_URL = '/admin/dashboard'
const AUDITS_URL = '/admin/course-audits'
const CATEGORIES_URL = '/categories'
const DASHBOARD = {
  summary: {
    pendingReviewCount: 2,
    courseCount: 8,
    publishedCourseCount: 5,
    learnerCount: 12,
    pendingModerationCount: 1,
  },
  learningStatusDistribution: { notStartedCount: 4, inProgressCount: 5, completedCount: 3 },
  recentAuditRecords: [
    {
      id: 'audit-1',
      courseId: 'course-1',
      courseTitle: '<img src=x onerror="window.attacked=1">',
      action: 'APPROVE',
      operator: { id: 'admin-1', displayName: '管理员' },
      fromStatus: 'PENDING_REVIEW',
      toStatus: 'PUBLISHED',
      reason: null,
      createdAt: '2026-11-28T00:00:00Z',
    },
  ],
}
const COURSE = {
  courseId: 'course-1',
  courseTitle: '示例课程',
  status: 'PENDING_REVIEW',
  sensitivity: 'NORMAL',
  category: { id: 'category-1', name: '技术', enabled: true },
  lecturer: { id: 'lecturer-1', displayName: '讲师' },
  cover: { status: 'PLACEHOLDER', url: null },
  validVideoCount: 1,
  completedVideoRecordCount: 0,
  learnerCount: 3,
  submittedAt: '2026-11-28T00:00:00Z',
  reviewedAt: null,
  rejectionReason: null,
  version: 2,
  updatedAt: '2026-11-28T00:00:00Z',
  capabilities: { canEdit: false, canSubmit: false, canPreview: true, canViewStats: true, canManageQuiz: false },
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null
let router: ReturnType<typeof createRouter> | null = null

async function mount(component: unknown): Promise<HTMLElement> {
  host = document.createElement('div')
  document.body.appendChild(host)
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { render: () => h('div') } },
      { path: '/admin/courses/:courseId/audit', component: { render: () => h('div') } },
    ],
  })
  await router.push('/')
  await router.isReady()
  app = createApp({ render: () => h(component as never) })
  app.use(ElementPlus)
  app.use(createPinia())
  app.use(router)
  app.mount(host)
  return host
}

async function until(check: () => boolean, describeState: () => string): Promise<void> {
  await vi.waitFor(() => {
    if (!check()) throw new Error(describeState())
  }, { timeout: 3000, interval: 20 })
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  mock.onGet(CATEGORIES_URL).reply(200, {
    code: 'OK', message: 'success', data: [{ id: 'category-1', name: '技术' }], requestId: 'req_categories',
  })
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  router = null
  document.body.innerHTML = ''
})

describe('admin dashboard and audit list', () => {
  it('renders dashboard metrics and recent audits with plain-text course content', async () => {
    mock.onGet(DASHBOARD_URL).reply(200, {
      code: 'OK', message: 'success', data: DASHBOARD, requestId: 'req_dashboard',
    })
    const root = await mount(DashboardView)
    await until(() => root.textContent?.includes('最近审核记录') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('待审核课程')
    expect(root.textContent).toContain('学习人数')
    expect(root.textContent).toContain('12')
    expect(root.textContent).toContain('审核通过')
    expect(root.textContent).toContain(DASHBOARD.recentAuditRecords[0].courseTitle)
    expect(root.querySelector('img[src="x"]')).toBeNull()
    expect(root.querySelector('[role="status"]')?.getAttribute('aria-live')).toBe('polite')
  })

  it('loads pending audits by default, filters, paginates and opens the audit deep link', async () => {
    mock.onGet(AUDITS_URL).reply(200, {
      code: 'OK', message: 'success',
      data: { items: [COURSE], total: 21, page: 1, pageSize: 20, totalPages: 2 },
      requestId: 'req_audits',
    })
    const root = await mount(CourseAuditListView)
    await until(() => root.textContent?.includes('示例课程') === true, () => root.textContent ?? '')
    const auditRequests = () => mock.history.get.filter((request) => request.url?.startsWith(AUDITS_URL))
    expect(Object.fromEntries(auditRequests()[0]?.params ?? [])).toMatchObject({ status: 'PENDING_REVIEW' })
    const keyword = root.querySelector('input[name="keyword"]') as HTMLInputElement | null
    keyword!.value = '示例'
    keyword!.dispatchEvent(new Event('input', { bubbles: true }))
    const filter = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '筛选')
    filter?.click()
    await nextTick()
    await until(() => auditRequests().length >= 2, () => 'missing filtered request')
    expect(Object.fromEntries(auditRequests()[1]?.params ?? [])).toMatchObject({ keyword: '示例' })
    const audit = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '审核详情')
    audit?.click()
    await vi.waitFor(() => expect(router?.currentRoute.value.path).toBe('/admin/courses/course-1/audit'))
  })

  it('shows loading failure and supports retry without inventing data', async () => {
    mock.onGet(AUDITS_URL).networkErrorOnce()
    mock.onGet(AUDITS_URL).reply(200, {
      code: 'OK', message: 'success',
      data: { items: [], total: 0, page: 1, pageSize: 20, totalPages: 0 },
      requestId: 'req_empty',
    })
    const root = await mount(CourseAuditListView)
    await until(() => root.textContent?.includes('审核列表加载失败') === true, () => root.textContent ?? '')
    const retry = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '重新加载')
    retry?.click()
    await until(() => root.textContent?.includes('暂无符合条件的课程') === true, () => root.textContent ?? '')
    expect(mock.history.get.filter((request) => request.url?.startsWith(AUDITS_URL))).toHaveLength(2)
  })
})
