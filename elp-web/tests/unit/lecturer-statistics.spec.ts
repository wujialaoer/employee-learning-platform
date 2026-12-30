import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createApp, h, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import StatisticsView from '@/pages/lecturer/StatisticsView.vue'

const mock = new MockAdapter(apiClient)
const OVERVIEW_URL = '/management/statistics/overview'
const COURSE_STATS_URL = '/management/statistics/courses'
const COURSES_URL = '/management/courses'
const CATEGORIES_URL = '/categories'

const OVERVIEW = {
  scope: 'OWN_COURSES',
  dateRange: { from: '2026-11-01', to: '2026-11-28' },
  metrics: {
    learnerCount: 12,
    learningSessionCount: 30,
    inProgressLearnerCount: 5,
    completedLearnerCount: 7,
    completedVideoCount: 42,
    ratingCount: 9,
    averageRating: 8.6,
  },
  learningStatusDistribution: { notStartedCount: 8, inProgressCount: 12, completedCount: 10 },
  commentSummary: { visibleCount: 9, hiddenCount: 2 },
}

const COURSE_STATS = {
  items: [
    {
      courseId: 'course-1',
      courseTitle: '<img src=x onerror="window.attacked=1">',
      category: { id: 'category-1', name: '技术', enabled: true },
      status: 'PUBLISHED',
      lecturer: { id: 'lecturer-1', displayName: '讲师' },
      learnerCount: 12,
      learningSessionCount: 30,
      inProgressLearnerCount: 5,
      completedLearnerCount: 7,
      completedVideoCount: 42,
      ratingCount: 9,
      averageRating: 8.6,
    },
  ],
  total: 1,
  page: 1,
  pageSize: 20,
  totalPages: 1,
}

function ok(data: unknown) {
  return { code: 'OK', message: 'success', data, requestId: 'req_statistics' }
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
  mock.onGet(CATEGORIES_URL).reply(200, ok([{ id: 'category-1', name: '技术' }]))
  mock.onGet(COURSES_URL).reply(200, ok({
    items: [{ courseId: 'course-1', courseTitle: '示例课程' }],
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

describe('lecturer statistics (1222 core)', () => {
  it('renders own-course counts and plain-text titles without trends, quizzes, drawers or percentages', async () => {
    const root = await mount()
    await until(() => root.textContent?.includes('本人课程统计列表') === true, () => root.textContent ?? '')

    expect(root.textContent).toContain('学习人数')
    expect(root.textContent).toContain('12')
    expect(root.textContent).toContain('本人课程')
    expect(root.textContent).toContain(COURSE_STATS.items[0].courseTitle)
    expect(root.querySelector('img[src="x"]')).toBeNull()
    expect(root.textContent).not.toContain('测验统计')
    expect(root.textContent).not.toContain('学员明细')
    expect(root.textContent?.toLowerCase()).not.toContain('progresspercent')
    expect(root.textContent?.toLowerCase()).not.toContain('completionrate')
  })

  it('switches range filter and resets cleanly', async () => {
    const root = await mount()
    await until(() => root.textContent?.includes('本人课程统计列表') === true, () => root.textContent ?? '')

    const btn90 = [...root.querySelectorAll<HTMLElement>('.el-radio-button')].find((el) =>
      el.textContent?.includes('近 90 天'),
    )
    btn90?.click()
    await nextTick()
    await until(() => mock.history.get.filter((r) => r.url === OVERVIEW_URL).length >= 2, () => 'missing 90d')
    expect(Object.fromEntries(mock.history.get.filter((r) => r.url === OVERVIEW_URL).at(-1)?.params ?? [])).toMatchObject({
      range: '90d',
    })
  })

  it('shows empty states and recovers from a network failure', async () => {
    mock.resetHandlers()
    mock.onGet(CATEGORIES_URL).reply(200, ok([{ id: 'category-1', name: '技术' }]))
    mock.onGet(COURSES_URL).reply(200, ok({ items: [], total: 0, page: 1, pageSize: 100, totalPages: 0 }))
    mock.onGet(OVERVIEW_URL).networkErrorOnce()
    mock.onGet(OVERVIEW_URL).reply(200, ok(OVERVIEW))
    mock.onGet(COURSE_STATS_URL).reply(200, ok({ items: [], total: 0, page: 1, pageSize: 20, totalPages: 0 }))
    const root = await mount()
    await until(() => root.textContent?.includes('统计加载失败') === true, () => root.textContent ?? '')
    const refresh = [...root.querySelectorAll('button')].find((b) => b.textContent?.trim() === '刷新')
    refresh?.click()
    await until(() => root.textContent?.includes('暂无课程统计数据') === true, () => root.textContent ?? '')
  })
})
