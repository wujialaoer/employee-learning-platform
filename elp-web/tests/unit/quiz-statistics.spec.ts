import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createApp, h, nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import QuizStatisticsPanel from '@/components/statistics/QuizStatisticsPanel.vue'

const mock = new MockAdapter(apiClient)
const URL = '/management/quiz-statistics'
const COURSE_OPTIONS = [{ id: 'course-1', title: '课程一' }, { id: 'course-2', title: '课程二' }]
const STATISTICS = {
  participantCount: 25,
  attemptCount: 40,
  averageScore: 78.5,
  scoreDistribution: [{ range: '0-59', count: 3 }, { range: '60-79', count: 12 }, { range: '80-100', count: 10 }],
  items: [{
    learner: { id: 'learner-1', displayName: '<img src=x onerror="window.attacked=1">' },
    attemptCount: 2,
    latestScore: 90,
    latestSubmittedAt: '2026-11-28T00:10:00Z',
  }],
  total: 25,
  page: 1,
  pageSize: 20,
  totalPages: 2,
}

function ok(data: unknown) {
  return { code: 'OK', message: 'success', data, requestId: 'req_quiz_statistics' }
}

function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>((done) => { resolve = done })
  return { promise, resolve }
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null

function mount(scope: 'OWN_COURSES' | 'ALL_COURSES' = 'OWN_COURSES'): HTMLElement {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(QuizStatisticsPanel, { scope, courseOptions: COURSE_OPTIONS }) })
  app.use(ElementPlus)
  app.mount(host)
  return host
}

async function until(check: () => boolean, describeState: () => string): Promise<void> {
  await vi.waitFor(() => {
    if (!check()) throw new Error(describeState())
  }, { timeout: 4000, interval: 20 })
}

function button(text: string): HTMLButtonElement {
  const node = [...(host?.querySelectorAll('button') ?? [])].find((item) => item.textContent?.trim() === text)
  if (!node) throw new Error(`missing button ${text}`)
  return node
}

async function fill(name: string, value: string): Promise<void> {
  const node = host?.querySelector<HTMLInputElement | HTMLSelectElement>(`[name="${name}"]`)
  if (!node) throw new Error(`missing ${name}`)
  const setter = Object.getOwnPropertyDescriptor(node instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype, 'value')?.set
  setter?.call(node, value)
  if (node instanceof HTMLSelectElement) {
    node.dispatchEvent(new Event('change', { bubbles: true }))
  } else {
    node.dispatchEvent(new Event('input', { bubbles: true }))
    if (node.type === 'date') node.dispatchEvent(new Event('change', { bubbles: true }))
  }
  await nextTick()
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  vi.restoreAllMocks()
  document.body.innerHTML = ''
})

describe('QuizStatisticsPanel', () => {
  it('renders independent full-scope summaries, distribution and plain-text learner details', async () => {
    mock.onGet(URL).reply(200, ok(STATISTICS))
    const root = mount()
    await until(() => root.textContent?.includes('学员成绩明细') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('仅统计本人课程')
    expect(root.textContent).toContain('不计入视频学习人数、完成人数或完成视频数')
    expect(root.textContent).toContain('参与人数')
    expect(root.textContent).toContain('25')
    expect(root.textContent).toContain('作答次数')
    expect(root.textContent).toContain('40')
    expect(root.textContent).toContain('78.5')
    expect(root.textContent).toContain('0-59')
    expect(root.textContent).toContain('90')
    expect(root.textContent).toContain(STATISTICS.items[0].learner.displayName)
    expect(root.querySelector('.learners img')).toBeNull()
    expect(root.innerHTML).toContain('&lt;img')
    expect(root.textContent?.toLowerCase()).not.toMatch(/progresspercent|completionrate|完成百分比/)
  })

  it('serializes filters and paginates learners without changing summary scope', async () => {
    mock.onGet(URL).reply(200, ok(STATISTICS))
    const root = mount('ALL_COURSES')
    await until(() => root.textContent?.includes('学员成绩明细') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('管理员可查看全部课程')

    await fill('dateFrom', '2026-11-01')
    await fill('dateTo', '2026-11-20')
    await fill('courseId', 'course-1')
    await fill('quizId', 'quiz-1')
    await fill('userId', 'learner-1')
    root.querySelector('form')?.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await until(() => mock.history.get.length === 2, () => 'missing filter request')
    expect(Object.fromEntries(mock.history.get[1]?.params ?? [])).toMatchObject({
      dateFrom: '2026-11-01', dateTo: '2026-11-20', courseId: 'course-1', quizId: 'quiz-1', userId: 'learner-1',
      sort: 'latestSubmittedAt', page: '1', pageSize: '20',
    })

    root.querySelector<HTMLButtonElement>('.el-pagination .btn-next')?.click()
    await until(() => mock.history.get.length === 3, () => 'missing page request')
    expect(Object.fromEntries(mock.history.get[2]?.params ?? [])).toMatchObject({ page: '2', pageSize: '20' })
    expect(root.textContent).toContain('25')
  })

  it('supports server-side sorting through the quiz-only sort control', async () => {
    mock.onGet(URL).reply(200, ok(STATISTICS))
    const root = mount()
    await until(() => root.textContent?.includes('学员成绩明细') === true, () => root.textContent ?? '')
    const selectInput = root.querySelector<HTMLInputElement>('.quiz-sort-select input')!
    selectInput.click()
    await nextTick()
    const option = [...document.querySelectorAll('.el-select-dropdown__item')].find((item) => item.textContent?.includes('按最近成绩'))
    expect(option).toBeDefined()
    option?.click()
    await until(() => mock.history.get.length === 2, () => 'missing sorted request')
    expect(Object.fromEntries(mock.history.get[1]?.params ?? [])).toMatchObject({ sort: 'latestScore', page: '1' })
  })

  it('renders empty and null-average states and recovers from a network failure', async () => {
    mock.onGet(URL).networkErrorOnce()
    mock.onGet(URL).reply(200, ok({
      participantCount: 0, attemptCount: 0, averageScore: null, scoreDistribution: [], items: [],
      total: 0, page: 1, pageSize: 20, totalPages: 0,
    }))
    const root = mount()
    await until(() => root.textContent?.includes('测验统计加载失败') === true, () => root.textContent ?? '')
    button('重试').click()
    await until(() => root.textContent?.includes('暂无符合条件的学员成绩') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('暂无成绩分布')
    expect(root.textContent).toContain('暂无')
  })

  it('rejects an inverted date range without sending a request', async () => {
    mock.onGet(URL).reply(200, ok(STATISTICS))
    const root = mount()
    await until(() => root.textContent?.includes('学员成绩明细') === true, () => root.textContent ?? '')
    mock.resetHistory()
    await fill('dateFrom', '2026-11-28')
    await fill('dateTo', '2026-11-01')
    root.querySelector('form')?.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await nextTick()
    expect(root.textContent).toContain('开始日期不得晚于结束日期')
    expect(mock.history.get).toHaveLength(0)
  })

  it('disables refresh, filters and pagination while a reload is pending', async () => {
    const pending = deferred<[number, ReturnType<typeof ok>]>()
    mock.onGet(URL).replyOnce(200, ok(STATISTICS))
    mock.onGet(URL).reply(() => pending.promise)
    const root = mount()
    await until(() => root.textContent?.includes('学员成绩明细') === true, () => root.textContent ?? '')

    const sortInput = root.querySelector<HTMLInputElement>('.quiz-sort-select input')!
    sortInput.click()
    await nextTick()
    ;[...document.querySelectorAll('.el-select-dropdown__item')].find((item) => item.textContent?.includes('按最近成绩'))?.click()
    await until(() => mock.history.get.length === 2, () => 'missing reload request')

    expect(button('刷新测验统计').disabled).toBe(true)
    expect(root.querySelector<HTMLInputElement>('[name="dateFrom"]')?.disabled).toBe(true)
    expect(root.querySelector<HTMLSelectElement>('[name="courseId"]')?.disabled).toBe(true)
    expect(root.querySelector<HTMLButtonElement>('.el-pagination .btn-next')?.disabled).toBe(true)
    expect(root.querySelector<HTMLElement>('.quiz-sort-select .el-select__wrapper')?.classList.contains('is-disabled')).toBe(true)

    pending.resolve([200, ok(STATISTICS)])
    await until(() => button('刷新测验统计').disabled === false, () => root.textContent ?? '')
  })

  it('ignores a superseded slow response after a newer filter request', async () => {
    const stale = deferred<[number, ReturnType<typeof ok>]>()
    const latest = deferred<[number, ReturnType<typeof ok>]>()
    let calls = 0
    mock.onGet(URL).reply(() => {
      calls += 1
      return calls === 1 ? stale.promise : latest.promise
    })
    const root = mount()
    await until(() => calls === 1, () => `calls=${calls}`)

    await fill('quizId', 'newer-filter')
    root.querySelector('form')?.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await until(() => calls === 2, () => `calls=${calls}`)

    latest.resolve([200, ok({
      ...STATISTICS,
      items: [{ ...STATISTICS.items[0], learner: { id: 'learner-2', displayName: '最新学员' } }],
    })])
    await until(() => root.textContent?.includes('最新学员') === true, () => root.textContent ?? '')
    stale.resolve([200, ok({
      ...STATISTICS,
      items: [{ ...STATISTICS.items[0], learner: { id: 'learner-1', displayName: '过期学员' } }],
    })])
    await nextTick()
    await nextTick()
    expect(root.textContent).toContain('最新学员')
    expect(root.textContent).not.toContain('过期学员')
  })
})
