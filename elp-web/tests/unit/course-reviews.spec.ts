import MockAdapter from 'axios-mock-adapter'
import { createApp, h, nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import CourseReviews from '@/components/course/CourseReviews.vue'

const mock = new MockAdapter(apiClient)
const REVIEWS_URL = '/courses/course-1/reviews'

const REVIEW = {
  id: 'review-1',
  user: { id: 'user-1', displayName: '学员' },
  rating: 5,
  content: '课程很好',
  reply: { content: '感谢反馈', repliedAt: '2026-11-28T00:00:00Z' },
  createdAt: '2026-11-27T00:00:00Z',
  moderationStatus: 'VISIBLE' as const,
}

function listData(myReview: any = null, items: any[] = [REVIEW]) {
  return {
    summary: { averageRating: 5, reviewCount: items.length, ratingDistribution: { '1': 0, '2': 0, '3': 0, '4': 0, '5': items.length } },
    myReview,
    items,
    total: items.length,
    page: 1,
    pageSize: 20,
    totalPages: 1,
  }
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null

function mount(canReview = true): HTMLElement {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(CourseReviews, { courseId: 'course-1', canReview }) })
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
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  document.body.innerHTML = ''
})

describe('CourseReviews', () => {
  it('renders public summary, reply and pagination', async () => {
    mock.onGet(REVIEWS_URL).reply(200, { code: 'OK', message: 'success', data: listData(), requestId: 'req_reviews' })
    const root = mount()
    await until(() => root.textContent?.includes('课程很好') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('5 分')
    expect(root.textContent).toContain('讲师回复：感谢反馈')
    expect(root.textContent).toContain('1 / 1')
  })

  it('shows my review and hides the submit form', async () => {
    mock.onGet(REVIEWS_URL).reply(200, { code: 'OK', message: 'success', data: listData(REVIEW, []), requestId: 'req_reviews' })
    const root = mount()
    await until(() => root.textContent?.includes('已评价') === true, () => root.textContent ?? '')
    expect(root.querySelector('textarea')).toBeNull()
  })

  it('submits once and reloads the list', async () => {
    mock.onGet(REVIEWS_URL).replyOnce(200, { code: 'OK', message: 'success', data: listData(null, []), requestId: 'req_1' })
    mock.onGet(REVIEWS_URL).reply(200, { code: 'OK', message: 'success', data: listData(REVIEW, [REVIEW]), requestId: 'req_2' })
    mock.onPost(REVIEWS_URL).reply(201, { code: 'OK', message: 'success', data: REVIEW, requestId: 'req_post' })
    const root = mount()
    await until(() => root.querySelector('textarea') !== null, () => root.textContent ?? '')
    const textarea = root.querySelector('textarea')
    if (!textarea) throw new Error('missing textarea')
    textarea.value = '课程很好'
    textarea.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()
    const form = root.querySelector('form')
    form?.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await until(() => root.textContent?.includes('已评价') === true, () => root.textContent ?? '')
    expect(mock.history.post).toHaveLength(1)
    expect(JSON.parse(String(mock.history.post[0]?.data))).toEqual({ rating: 5, content: '课程很好' })
  })

  it('renders XSS payloads as text and never creates elements', async () => {
    const payload = '<img src=x onerror="window.attacked=1">'
    mock.onGet(REVIEWS_URL).reply(200, { code: 'OK', message: 'success', data: listData(null, [{ ...REVIEW, content: payload }]), requestId: 'req_xss' })
    const root = mount(false)
    await until(() => root.textContent?.includes(payload) === true, () => root.textContent ?? '')
    expect(root.querySelector('.review-item img')).toBeNull()
    expect(root.innerHTML).toContain('&lt;img')
  })

  it('does not show a review form without permission', async () => {
    mock.onGet(REVIEWS_URL).reply(200, { code: 'OK', message: 'success', data: listData(null, []), requestId: 'req_reviews' })
    const root = mount(false)
    await until(() => root.textContent?.includes('暂无公开评价') === true, () => root.textContent ?? '')
    expect(root.querySelector('textarea')).toBeNull()
  })
})
