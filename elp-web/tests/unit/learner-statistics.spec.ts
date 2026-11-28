import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createApp, h, nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import { getLearnerStatistics } from '@/api/statistics/admin'
import LearnerCourseDrawer from '@/components/statistics/LearnerCourseDrawer.vue'

const mock = new MockAdapter(apiClient)
const URL = '/management/statistics/learners/user-1'
const DATA = {
  learner: { id: 'user-1', username: 'employee', displayName: '学员<img src=x onerror=alert(1)>' },
  scope: 'OWN_COURSES',
  items: [{
    courseId: 'course-1', courseTitle: '课程一', lecturer: { id: 'lecturer-1', displayName: '讲师' },
    status: 'IN_PROGRESS', completedVideoCount: 2, totalVideoCount: 5,
    lastLearnedAt: '2026-11-28T00:00:00Z', startedAt: '2026-11-20T00:00:00Z', completedAt: null,
  }],
  total: 1, page: 1, pageSize: 20, totalPages: 1,
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null

async function mount() {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(LearnerCourseDrawer, {
    modelValue: true, userId: 'user-1', learnerName: DATA.learner.displayName,
  }) })
  app.use(ElementPlus)
  app.mount(host)
  return host
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  mock.onGet(URL).reply(200, { code: 'OK', message: 'success', data: DATA, requestId: 'req_learner' })
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  document.body.innerHTML = ''
})

describe('learner cross-course statistics', () => {
  it('sends date, category and status filters to the API', async () => {
    await expect(getLearnerStatistics('user-1', {
      dateFrom: '2026-11-01', dateTo: '2026-11-28', categoryId: 'category-1',
      status: 'COMPLETED', page: 2, pageSize: 50,
    })).resolves.toEqual(DATA)
    expect(Object.fromEntries(mock.history.get[0]?.params ?? [])).toEqual({
      dateFrom: '2026-11-01', dateTo: '2026-11-28', categoryId: 'category-1',
      status: 'COMPLETED', page: '2', pageSize: '50',
    })
  })

  it('renders plain-text records and count fields without percentages', async () => {
    await mount()
    await vi.waitFor(() => expect(document.body.textContent).toContain('课程一'))
    expect(document.body.textContent).toContain('2 / 5')
    expect(document.body.textContent).toContain(DATA.learner.displayName)
    expect(document.body.querySelector('img[src="x"]')).toBeNull()
    expect(document.body.textContent?.toLowerCase()).not.toContain('percent')
    expect(Object.fromEntries(mock.history.get[0]?.params ?? [])).toMatchObject({ page: '1', pageSize: '20' })
  })

  it('sends course and status filters and shows a retryable error', async () => {
    mock.resetHandlers()
    mock.onGet(URL).networkErrorOnce()
    mock.onGet(URL).reply(200, { code: 'OK', message: 'success', data: DATA, requestId: 'req_retry' })
    await mount()
    await vi.waitFor(() => expect(document.body.textContent).toContain('学员跨课程明细加载失败'))
    const courseInput = document.querySelector<HTMLInputElement>('input[placeholder="课程 ID（可选）"]')
    if (!courseInput) throw new Error('missing course filter')
    courseInput.value = 'course-1'
    courseInput.dispatchEvent(new Event('input', { bubbles: true }))
    const dates = document.querySelectorAll<HTMLInputElement>('input[type="date"]')
    dates[0]!.value = '2026-11-01'
    dates[0]!.dispatchEvent(new Event('input', { bubbles: true }))
    dates[1]!.value = '2026-11-28'
    dates[1]!.dispatchEvent(new Event('input', { bubbles: true }))
    const filter = [...document.querySelectorAll('button')].find((button) => button.textContent?.trim() === '筛选')
    filter?.click()
    await nextTick()
    await vi.waitFor(() => expect(mock.history.get.length).toBe(2))
    expect(Object.fromEntries(mock.history.get[1]?.params ?? [])).toMatchObject({
      courseId: 'course-1', dateFrom: '2026-11-01', dateTo: '2026-11-28', page: '1',
    })
  })
})
