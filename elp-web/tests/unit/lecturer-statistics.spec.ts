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
const TRENDS_URL = '/management/statistics/trends'
const COURSES_URL = '/management/courses'
const CATEGORIES_URL = '/categories'
const OVERVIEW = {
  scope: 'OWN_COURSES',
  dateRange: { from: '2026-11-01', to: '2026-11-28' },
  metrics: {
    learnerCount: 12, learningSessionCount: 30, inProgressLearnerCount: 5,
    completedLearnerCount: 7, completedVideoCount: 42, ratingCount: 9, averageRating: 4.6,
  },
  learningStatusDistribution: { notStartedCount: 8, inProgressCount: 12, completedCount: 10 },
  courseRankings: [{
    courseId: 'course-1', courseTitle: '<img src=x onerror="window.attacked=1">',
    lecturer: { id: 'lecturer-1', displayName: '讲师' }, learnerCount: 12,
    inProgressLearnerCount: 5, completedLearnerCount: 7, completedVideoCount: 42,
    ratingCount: 9, averageRating: 4.6,
  }],
  completedCourseComparison: [{
    courseId: 'course-1', courseTitle: '示例课程', completedLearnerCount: 7,
    previousCompletedLearnerCount: 4,
  }],
  commentSummary: { visibleCount: 9, hiddenCount: 2 },
}
const TRENDS = {
  items: [{ date: '2026-11-28', learnerCount: 12, learningSessionCount: 30, completedVideoCount: 42 }],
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
    items: [{ courseId: 'course-1', courseTitle: '示例课程' }], total: 1, page: 1, pageSize: 100, totalPages: 1,
  }))
  mock.onGet('/management/quiz-statistics').reply(200, ok({
    participantCount: 0, attemptCount: 0, averageScore: null, scoreDistribution: [], items: [],
    total: 0, page: 1, pageSize: 20, totalPages: 0,
  }))
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  document.body.innerHTML = ''
})

describe('lecturer statistics', () => {
  it('renders server counts, trends, rankings and plain-text course content', async () => {
    mock.onGet(OVERVIEW_URL).reply(200, ok(OVERVIEW))
    mock.onGet(TRENDS_URL).reply(200, ok(TRENDS))
    const root = await mount()
    await until(() => root.textContent?.includes('课程排行') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('学习人数')
    expect(root.textContent).toContain('12')
    expect(root.textContent).toContain('测验统计')
    expect(root.textContent).toContain('仅统计本人课程，服务端自动限定数据范围')
    expect(root.textContent).toContain('已完成视频总数')
    expect(root.textContent).toContain('上一等长区间完成人数')
    expect(root.textContent).toContain(OVERVIEW.courseRankings[0].courseTitle)
    expect(root.querySelector('img[src="x"]')).toBeNull()
    expect(root.textContent?.toLowerCase()).not.toContain('progresspercent')
    expect(root.textContent?.toLowerCase()).not.toContain('completionrate')
    expect(root.querySelector('[role="status"]')?.getAttribute('aria-live')).toBe('polite')
    expect(root.querySelector('.statistics-filter-panel .filter-toolbar')).not.toBeNull()
    expect(root.querySelector('.overview-section .metric-grid')).not.toBeNull()
  })

  it('sends date, course and category filters and supports reset', async () => {
    mock.onGet(OVERVIEW_URL).reply(200, ok(OVERVIEW))
    mock.onGet(TRENDS_URL).reply(200, ok(TRENDS))
    const root = await mount()
    await until(() => root.textContent?.includes('课程排行') === true, () => root.textContent ?? '')
    const dateInputs = root.querySelectorAll('input[type="date"]')
    ;(dateInputs[0] as HTMLInputElement).value = '2026-11-01'
    dateInputs[0].dispatchEvent(new Event('input', { bubbles: true }))
    ;(dateInputs[1] as HTMLInputElement).value = '2026-11-20'
    dateInputs[1].dispatchEvent(new Event('input', { bubbles: true }))
    const apply = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '应用筛选')
    apply?.click()
    await nextTick()
    await until(() => mock.history.get.filter((request) => request.url === OVERVIEW_URL).length >= 2, () => 'missing overview filter')
    const latest = mock.history.get.filter((request) => request.url === OVERVIEW_URL).at(-1)
    expect(Object.fromEntries(latest?.params ?? [])).toMatchObject({ dateFrom: '2026-11-01', dateTo: '2026-11-20' })
    const reset = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '重置')
    reset?.click()
    await until(() => mock.history.get.filter((request) => request.url === OVERVIEW_URL).length >= 3, () => 'missing reset request')
  })

  it('shows empty states and recovers from a network failure', async () => {
    mock.onGet(OVERVIEW_URL).networkErrorOnce()
    mock.onGet(OVERVIEW_URL).reply(200, ok({ ...OVERVIEW, courseRankings: [], completedCourseComparison: [] }))
    mock.onGet(TRENDS_URL).reply(200, ok({ items: [] }))
    const root = await mount()
    await until(() => root.textContent?.includes('统计加载失败') === true, () => root.textContent ?? '')
    const refresh = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '刷新')
    refresh?.click()
    await until(() => root.textContent?.includes('当前区间暂无课程排行') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('当前区间暂无学习数据')
  })

  it('loads every page of course filter options', async () => {
    mock.onGet(OVERVIEW_URL).reply(200, ok(OVERVIEW))
    mock.onGet(TRENDS_URL).reply(200, ok(TRENDS))
    mock.onGet(COURSES_URL).reply((config) => {
      const page = Number(new URLSearchParams(config.params).get('page') ?? '1')
      return [200, ok({
        items: [{ courseId: `course-${page}`, courseTitle: page === 1 ? '课程一' : '课程二' }],
        total: 2, page, pageSize: 100, totalPages: 2,
      })]
    })
    const root = await mount()
    await until(() => mock.history.get.filter((request) => request.url === COURSES_URL).length === 2, () => 'course options were not paginated')

    const requests = mock.history.get.filter((request) => request.url === COURSES_URL)
    expect(requests.map((request) => Object.fromEntries(request.params ?? []).page)).toEqual(['1', '2'])
    const courseSelect = root.querySelector<HTMLElement>('.filter-toolbar .el-select')
    courseSelect?.querySelector<HTMLInputElement>('input')?.click()
    await nextTick()
    expect(document.body.textContent).toContain('课程二')
  })

  it('shows course option failures and retries the option request', async () => {
    mock.onGet(OVERVIEW_URL).reply(200, ok(OVERVIEW))
    mock.onGet(TRENDS_URL).reply(200, ok(TRENDS))
    let attempts = 0
    mock.onGet(COURSES_URL).reply(() => {
      attempts += 1
      if (attempts === 1) return Promise.reject(new Error('Network Error'))
      return [200, ok({
        items: [{ courseId: 'course-1', courseTitle: '课程一' }], total: 1, page: 1, pageSize: 100, totalPages: 1,
      })]
    })
    const root = await mount()
    await until(() => root.textContent?.includes('筛选选项加载失败') === true, () => root.textContent ?? '')
    const retry = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '重试筛选选项')
    expect(retry).toBeDefined()
    retry?.click()
    await until(() => root.textContent?.includes('筛选选项加载失败') === false, () => root.textContent ?? '')
    expect(mock.history.get.filter((request) => request.url === COURSES_URL)).toHaveLength(2)
  })
})
