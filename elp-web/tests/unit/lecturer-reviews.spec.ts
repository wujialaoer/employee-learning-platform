import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createApp, h, nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import ReviewsView from '@/pages/lecturer/ReviewsView.vue'

const mock = new MockAdapter(apiClient)
const REVIEWS_URL = '/management/reviews'
const COURSES_URL = '/management/courses'

const REVIEW = {
  id: 'review-1',
  course: { id: 'course-1', title: '本人课程' },
  user: { id: 'user-1', displayName: '学员' },
  rating: 5,
  content: '课程很好',
  moderationStatus: 'VISIBLE' as const,
  version: 0,
  reply: null,
  createdAt: '2026-11-27T00:00:00Z',
}

function listData(items: any[] = [REVIEW]) {
  return { items, total: items.length, page: 1, pageSize: 20, totalPages: 1 }
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null

function mount(): HTMLElement {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(ReviewsView) })
  app.use(ElementPlus)
  app.mount(host)
  return host
}

async function until(check: () => boolean, describeState: () => string): Promise<void> {
  await vi.waitFor(
    () => {
      if (!check()) throw new Error(describeState())
    },
    { timeout: 3000, interval: 20 },
  )
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  mock.onGet(COURSES_URL).reply(200, {
    code: 'OK',
    message: 'success',
    data: { items: [{ courseId: 'course-1', courseTitle: '本人课程' }], total: 1, page: 1, pageSize: 100, totalPages: 1 },
    requestId: 'req_courses',
  })
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  document.body.innerHTML = ''
})

describe('lecturer reviews', () => {
  it('loads own reviews and creates a reply with version zero', async () => {
    mock.onGet(REVIEWS_URL).replyOnce(200, { code: 'OK', message: 'success', data: listData(), requestId: 'req_1' })
    const replied = { ...REVIEW, reply: { content: '感谢反馈', version: 0, repliedAt: '2026-11-28T00:00:00Z' } }
    mock.onGet(REVIEWS_URL).reply(200, { code: 'OK', message: 'success', data: listData([replied]), requestId: 'req_2' })
    mock.onPut('/management/reviews/review-1/reply').reply(200, {
      code: 'OK',
      message: 'success',
      data: replied.reply,
      requestId: 'req_put',
    })
    const root = mount()
    await until(() => root.textContent?.includes('课程很好') === true, () => root.textContent ?? '')
    const replyButton = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '回复')
    replyButton?.click()
    await nextTick()
    const textarea = root.querySelector('textarea')
    if (!textarea) throw new Error('missing reply editor')
    textarea.value = '感谢反馈'
    textarea.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()
    const saveButton = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '保存回复')
    saveButton?.click()
    await until(() => root.textContent?.includes('版本 0') === true, () => root.textContent ?? '')
    expect(JSON.parse(String(mock.history.put[0]?.data))).toEqual({ content: '感谢反馈', version: 0 })
  })

  it('reloads on version conflict and keeps the editor draft', async () => {
    mock.onGet(REVIEWS_URL).replyOnce(200, { code: 'OK', message: 'success', data: listData(), requestId: 'req_1' })
    const latest = { ...REVIEW, reply: { content: '服务器最新', version: 1, repliedAt: '2026-11-28T00:00:00Z' } }
    mock.onGet(REVIEWS_URL).reply(200, { code: 'OK', message: 'success', data: listData([latest]), requestId: 'req_2' })
    mock.onPut('/management/reviews/review-1/reply').reply(409, {
      code: 'VERSION_CONFLICT',
      message: 'conflict',
      data: { version: 1 },
      requestId: 'req_conflict',
    })
    const root = mount()
    await until(() => root.textContent?.includes('课程很好') === true, () => root.textContent ?? '')
    const replyButton = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '回复')
    replyButton?.click()
    await nextTick()
    const textarea = root.querySelector('textarea')
    if (!textarea) throw new Error('missing reply editor')
    textarea.value = '我的草稿'
    textarea.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()
    const saveButton = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '保存回复')
    saveButton?.click()
    await until(() => root.textContent?.includes('回复版本已变化') === true, () => root.textContent ?? '')
    expect(root.querySelector('textarea')?.value).toBe('我的草稿')
    expect(mock.history.put).toHaveLength(1)
  })

  it('renders hidden status and XSS payloads as text', async () => {
    const payload = '<img src=x onerror="window.attacked=1">'
    mock.onGet(REVIEWS_URL).reply(200, {
      code: 'OK',
      message: 'success',
      data: listData([{ ...REVIEW, content: payload, moderationStatus: 'HIDDEN' }]),
      requestId: 'req_xss',
    })
    const root = mount()
    await until(() => root.textContent?.includes(payload) === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('已隐藏')
    expect(root.querySelector('.review-card img')).toBeNull()
  })
})
