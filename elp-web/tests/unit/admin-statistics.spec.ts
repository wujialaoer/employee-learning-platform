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
const TRENDS_URL = '/management/statistics/trends'
const COURSE_STATS_URL = '/management/statistics/courses'
const LEARNERS_URL = '/management/statistics/courses/course-1/learners'
const OVERVIEW = {
  scope: 'ALL_COURSES', dateRange: { from: '2026-11-01', to: '2026-11-28' },
  metrics: {
    learnerCount: 20, learningSessionCount: 50, inProgressLearnerCount: 8,
    completedLearnerCount: 12, completedVideoCount: 60, ratingCount: 15, averageRating: 4.7,
  },
  learningStatusDistribution: { notStartedCount: 10, inProgressCount: 20, completedCount: 30 },
  courseRankings: [], completedCourseComparison: [{
    courseId: 'course-1', courseTitle: '课程一', completedLearnerCount: 12, previousCompletedLearnerCount: 9,
  }],
  commentSummary: { visibleCount: 15, hiddenCount: 3 },
}
const TRENDS = { items: [{ date: '2026-11-28', learnerCount: 20, learningSessionCount: 50, completedVideoCount: 60 }] }
const COURSE_STATS = {
  items: [{
    courseId: 'course-1', courseTitle: '课程一', lecturer: { id: 'lecturer-1', displayName: '讲师' },
    learnerCount: 20, inProgressLearnerCount: 8, completedLearnerCount: 12,
    completedVideoCount: 60, ratingCount: 15, averageRating: 4.7,
  }],
  total: 21, page: 1, pageSize: 20, totalPages: 2,
}
const LEARNERS = {
  items: [{
    learner: { id: 'user-1', displayName: '学员一' }, status: 'IN_PROGRESS',
    completedVideoCount: 3, totalVideoCount: 8, lastLearnedAt: '2026-11-28T00:00:00Z',
    startedAt: '2026-11-20T00:00:00Z', completedAt: null,
  }],
  total: 1, page: 1, pageSize: 20, totalPages: 1,
}

function ok(data: unknown) {
  return { code: 'OK', message: 'success', data, requestId: 'req_admin_stats' }
}

function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>((done) => { resolve = done })
  return { promise, resolve }
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null

async function mount(): Promise<HTMLElement> {
  host = document.createElement('div')
  document.body.appendChild(host)
  const router = createRouter({
    history: createMemoryHistory(), routes: [{ path: '/', component: { render: () => h('div') } }],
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
    items: [{ courseId: 'course-1', courseTitle: '课程一', lecturer: { id: 'lecturer-1', displayName: '讲师' } }],
    total: 1, page: 1, pageSize: 100, totalPages: 1,
  }))
  mock.onGet(OVERVIEW_URL).reply(200, ok(OVERVIEW))
  mock.onGet(TRENDS_URL).reply(200, ok(TRENDS))
  mock.onGet(COURSE_STATS_URL).reply(200, ok(COURSE_STATS))
  mock.onGet(LEARNERS_URL).reply(200, ok(LEARNERS))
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

describe('admin statistics', () => {
  it('renders platform metrics, accessible trend and opens the learner drawer', async () => {
    const root = await mount()
    await until(() => root.textContent?.includes('课程统计与排行') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('学习人数')
    expect(root.textContent).toContain('20')
    expect(root.textContent).toContain('测验统计')
    expect(root.textContent).toContain('不计入视频学习人数、完成人数或完成视频数')
    expect(root.querySelector('[role="img"]')?.getAttribute('aria-label')).toContain('具体数值见下方表格')
    expect(root.textContent?.toLowerCase()).not.toContain('progresspercent')
    const open = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '学员明细')
    open?.click()
    await nextTick()
    await until(() => document.body.textContent?.includes('学员一') === true, () => document.body.textContent ?? '')
    expect(document.body.textContent).toContain('3 / 8')
    expect(mock.history.get.some((request) => request.url === LEARNERS_URL)).toBe(true)
    expect(document.body.textContent).not.toContain('单学员跨课程明细')
  })

  it('sorts and paginates course statistics without changing the overview', async () => {
    const root = await mount()
    await until(() => root.textContent?.includes('课程统计与排行') === true, () => root.textContent ?? '')
    const initialOverviewCount = mock.history.get.filter((request) => request.url === OVERVIEW_URL).length
    const selects = root.querySelectorAll('.sort-select')
    expect(selects).toHaveLength(1)
    const sortInput = selects[0].querySelector('input') as HTMLInputElement
    sortInput.click()
    await nextTick()
    const completedOption = [...document.querySelectorAll('.el-select-dropdown__item')].find((item) => item.textContent?.includes('按已完成人数'))
    completedOption?.click()
    await nextTick()
    await until(() => mock.history.get.filter((request) => request.url === COURSE_STATS_URL).length >= 2, () => 'missing sorted request')
    const sorted = mock.history.get.filter((request) => request.url === COURSE_STATS_URL).at(-1)
    expect(Object.fromEntries(sorted?.params ?? [])).toMatchObject({ sort: 'completedLearnerCount', page: '1' })
    expect(mock.history.get.filter((request) => request.url === OVERVIEW_URL)).toHaveLength(initialOverviewCount)
  })

  it('shows empty and failure states for course statistics', async () => {
    mock.onGet(COURSE_STATS_URL).reply(200, ok({ items: [], total: 0, page: 1, pageSize: 20, totalPages: 0 }))
    const root = await mount()
    await until(() => root.textContent?.includes('暂无符合条件的课程统计') === true, () => root.textContent ?? '')
    mock.onGet(COURSE_STATS_URL).networkError()
    const refresh = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '刷新')
    refresh?.click()
    await until(() => root.textContent?.includes('课程统计加载失败') === true, () => root.textContent ?? '')
  })

  it('loads every page of course filter options, including lecturers from later pages', async () => {
    mock.onGet('/management/courses').reply((config) => {
      const page = Number(new URLSearchParams(config.params).get('page') ?? '1')
      const item = page === 1
        ? { courseId: 'course-1', courseTitle: '课程一', lecturer: { id: 'lecturer-1', displayName: '讲师一' } }
        : { courseId: 'course-2', courseTitle: '课程二', lecturer: { id: 'lecturer-2', displayName: '讲师二' } }
      return [200, ok({ items: [item], total: 2, page, pageSize: 100, totalPages: 2 })]
    })
    const root = await mount()
    await until(() => mock.history.get.filter((request) => request.url === '/management/courses').length >= 2, () => 'course options were not paginated')

    const requests = mock.history.get.filter((request) => request.url === '/management/courses')
    expect(requests.map((request) => Object.fromEntries(request.params ?? []).page)).toEqual(['1', '2'])
    const lecturerSelect = root.querySelectorAll<HTMLElement>('.filter-grid .el-select')[2]
    lecturerSelect?.querySelector<HTMLInputElement>('input')?.click()
    await nextTick()
    expect(document.body.textContent).toContain('讲师二')
  })

  it('shows filter option failures and retries without swallowing the error', async () => {
    let attempts = 0
    mock.onGet('/management/courses').reply(() => {
      attempts += 1
      if (attempts === 1) return Promise.reject(new Error('Network Error'))
      return [200, ok({
        items: [{ courseId: 'course-1', courseTitle: '课程一', lecturer: { id: 'lecturer-1', displayName: '讲师' } }],
        total: 1, page: 1, pageSize: 100, totalPages: 1,
      })]
    })
    const root = await mount()
    await until(() => root.textContent?.includes('筛选选项加载失败') === true, () => root.textContent ?? '')
    const retry = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '重试筛选选项')
    expect(retry).toBeDefined()
    retry?.click()
    await until(() => root.textContent?.includes('筛选选项加载失败') === false, () => root.textContent ?? '')
    expect(mock.history.get.filter((request) => request.url === '/management/courses')).toHaveLength(2)
  })

  it('ignores stale course statistic responses after newer sorting and pagination', async () => {
    const stale = deferred<[number, ReturnType<typeof ok>]>()
    const latest = deferred<[number, ReturnType<typeof ok>]>()
    let statsCalls = 0
    mock.onGet(COURSE_STATS_URL).reply(() => {
      statsCalls += 1
      if (statsCalls === 2) return stale.promise
      if (statsCalls === 3) return latest.promise
      return [200, ok(COURSE_STATS)]
    })
    const root = await mount()
    await until(() => root.textContent?.includes('课程一') === true, () => root.textContent ?? '')

    const sortInput = root.querySelector<HTMLInputElement>('.sort-select input')!
    sortInput.click()
    await nextTick()
    ;[...document.querySelectorAll('.el-select-dropdown__item')].find((item) => item.textContent?.includes('按已完成人数'))?.click()
    await until(() => statsCalls === 2, () => `statsCalls=${statsCalls}`)
    root.querySelector<HTMLButtonElement>('.el-pagination .btn-next')?.click()
    await until(() => statsCalls === 3, () => `statsCalls=${statsCalls}`)

    latest.resolve([200, ok({
      ...COURSE_STATS,
      items: [{ ...COURSE_STATS.items[0], courseId: 'course-2', courseTitle: '第二页最新课程' }],
      page: 2,
    })])
    await until(() => root.textContent?.includes('第二页最新课程') === true, () => root.textContent ?? '')
    stale.resolve([200, ok({
      ...COURSE_STATS,
      items: [{ ...COURSE_STATS.items[0], courseTitle: '过期排序结果' }],
      page: 1,
    })])
    await nextTick()
    expect(root.textContent).toContain('第二页最新课程')
    expect(root.textContent).not.toContain('过期排序结果')
  })
})
