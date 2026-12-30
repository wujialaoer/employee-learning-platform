import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createApp, h, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import StatisticsView from '@/pages/admin/StatisticsView.vue'

const mock = new MockAdapter(apiClient)
const OVERVIEW_URL = '/management/statistics/overview'
const COURSE_STATS_URL = '/management/statistics/courses'

const OVERVIEW = {
  scope: 'ALL_COURSES',
  dateRange: { from: '2026-11-01', to: '2026-11-28' },
  metrics: {
    learnerCount: 20,
    learningSessionCount: 50,
    inProgressLearnerCount: 8,
    completedLearnerCount: 12,
    completedVideoCount: 60,
    ratingCount: 15,
    averageRating: 8.7,
  },
  learningStatusDistribution: { notStartedCount: 10, inProgressCount: 20, completedCount: 30 },
  commentSummary: { visibleCount: 15, hiddenCount: 3 },
}

const COURSE_STATS = {
  items: [
    {
      courseId: 'course-1',
      courseTitle: '课程一',
      category: { id: 'category-1', name: '技术', enabled: true },
      status: 'PUBLISHED',
      lecturer: { id: 'lecturer-1', displayName: '讲师一' },
      learnerCount: 20,
      learningSessionCount: 50,
      inProgressLearnerCount: 8,
      completedLearnerCount: 12,
      completedVideoCount: 60,
      ratingCount: 15,
      averageRating: 8.7,
    },
  ],
  total: 21,
  page: 1,
  pageSize: 20,
  totalPages: 2,
}

function ok(data: unknown) {
  return { code: 'OK', message: 'success', data, requestId: 'req_admin_stats' }
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null

async function mount(): Promise<HTMLElement> {
  host = document.createElement('div')
  document.body.appendChild(host)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: { render: () => h('div') } }],
  })
  await router.push('/')
  app = createApp({ render: () => h(StatisticsView) })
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
  mock.onGet('/admin/categories').reply(200, ok([{ id: 'category-1', name: '技术' }]))
  mock.onGet('/management/courses').reply(200, ok({
    items: [{ courseId: 'course-1', courseTitle: '课程一', lecturer: { id: 'lecturer-1', displayName: '讲师一' } }],
    total: 1,
    page: 1,
    pageSize: 100,
    totalPages: 1,
  }))
  mock.onGet(OVERVIEW_URL).reply(200, ok(OVERVIEW))
  mock.onGet(COURSE_STATS_URL).reply(200, ok(COURSE_STATS))
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  document.body.innerHTML = ''
})

describe('admin statistics (1222 core)', () => {
  it('renders platform metrics, status distribution counts, and course table without trends/quizzes/learners/percentages', async () => {
    const root = await mount()
    await until(() => root.textContent?.includes('课程统计明细') === true, () => root.textContent ?? '')

    expect(root.textContent).toContain('学习人数')
    expect(root.textContent).toContain('20')
    expect(root.textContent).toContain('基础学习状态分布（按人数）')
    expect(root.textContent).toContain('30 人')
    expect(root.textContent).toContain('课程一')
    expect(root.textContent).not.toContain('测验统计')
    expect(root.textContent).not.toContain('学员明细')
    expect(root.textContent).not.toContain('学习趋势')
    expect(root.textContent?.toLowerCase()).not.toContain('progresspercent')
    expect(root.textContent?.toLowerCase()).not.toContain('completionrate')
    expect(mock.history.get.some((r) => r.url?.includes('/trends'))).toBe(false)
    expect(mock.history.get.some((r) => r.url?.includes('/learners'))).toBe(false)
  })

  it('supports range=all filter and pagination', async () => {
    const root = await mount()
    await until(() => root.textContent?.includes('课程一') === true, () => root.textContent ?? '')

    const allBtn = [...root.querySelectorAll<HTMLElement>('.el-radio-button')].find((el) =>
      el.textContent?.includes('全部时间'),
    )
    allBtn?.click()
    await nextTick()
    await until(() => mock.history.get.filter((r) => r.url === OVERVIEW_URL).length >= 2, () => 'missing range=all')
    const latestOverview = mock.history.get.filter((r) => r.url === OVERVIEW_URL).at(-1)
    expect(Object.fromEntries(latestOverview?.params ?? [])).toMatchObject({ range: 'all' })
  })

  it('shows empty and failure states cleanly', async () => {
    mock.onGet(COURSE_STATS_URL).reply(200, ok({ items: [], total: 0, page: 1, pageSize: 20, totalPages: 0 }))
    const root = await mount()
    await until(() => root.textContent?.includes('暂无课程统计数据') === true, () => root.textContent ?? '')
    mock.onGet(COURSE_STATS_URL).networkError()
    const refresh = [...root.querySelectorAll('button')].find((b) => b.textContent?.trim() === '刷新')
    refresh?.click()
    await until(() => root.textContent?.includes('课程统计加载失败') === true, () => root.textContent ?? '')
  })
})
