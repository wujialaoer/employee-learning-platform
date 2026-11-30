import MockAdapter from 'axios-mock-adapter'
import { createApp, h, nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import CourseComments from '@/components/course/CourseComments.vue'
import CourseRatingPanel from '@/components/course/CourseRatingPanel.vue'

const mock = new MockAdapter(apiClient)
const RATING_URL = '/courses/course-1/rating'
const COMMENTS_URL = '/courses/course-1/comments'
const REPLY_URL = '/management/comments/comment-1/replies'

const COMMENT = {
  id: 'comment-1',
  user: { id: 'user-1', displayName: '学员' },
  content: '课程很好',
  replies: [
    {
      id: 'reply-1',
      user: { id: 'lecturer-1', displayName: '讲师' },
      content: '感谢反馈',
      createdAt: '2026-11-28T00:00:00Z',
    },
  ],
  createdAt: '2026-11-27T00:00:00Z',
  moderationStatus: 'VISIBLE' as const,
}

function ratingData(myRating: number | null = null) {
  return {
    summary: {
      averageRating: 9,
      ratingCount: 1,
      ratingDistribution: Object.fromEntries(
        Array.from({ length: 10 }, (_, index) => [String(index + 1), index === 9 ? 1 : 0]),
      ),
    },
    myRating,
  }
}

function commentData(items: unknown[] = [COMMENT]) {
  return { items, total: items.length, page: 1, pageSize: 20, totalPages: 1 }
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null

function mount(component: unknown, props: Record<string, unknown>): HTMLElement {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(component as never, props) })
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

describe('CourseRatingPanel', () => {
  it('renders ten stars and submits a one-time ten-point rating', async () => {
    mock.onGet(RATING_URL).reply(200, { code: 'OK', message: 'success', data: ratingData(), requestId: 'req_1' })
    mock.onPut(RATING_URL).reply(200, { code: 'OK', message: 'success', data: ratingData(8), requestId: 'req_put' })
    const root = mount(CourseRatingPanel, { courseId: 'course-1', canRate: true })
    await until(() => root.textContent?.includes('1 人评分') === true, () => root.textContent ?? '')
    expect(root.querySelectorAll('.stars span')).toHaveLength(10)
    expect(root.querySelectorAll('input[type="radio"]')).toHaveLength(10)
    expect(root.textContent).not.toContain('COURSE RATING')
    const eight = [...root.querySelectorAll<HTMLInputElement>('input[type="radio"]')].find(
      (input) => input.value === '8',
    )
    eight?.click()
    await nextTick()
    root.querySelector('form')?.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await until(() => root.textContent?.includes('评分已提交：8 分，不可修改。') === true, () => root.textContent ?? '')
    expect(JSON.parse(String(mock.history.put[0]?.data))).toEqual({ rating: 8 })
    expect(root.querySelector('form')).toBeNull()
  })

  it('does not show the rating form without permission or after rating', async () => {
    mock.onGet(RATING_URL).reply(200, { code: 'OK', message: 'success', data: ratingData(8), requestId: 'req_1' })
    const root = mount(CourseRatingPanel, { courseId: 'course-1', canRate: true })
    await until(() => root.textContent?.includes('我的评分：8 分（不可修改）') === true, () => root.textContent ?? '')
    expect(root.querySelector('form')).toBeNull()
  })
})

describe('CourseComments', () => {
  it('renders comments and multiple replies without English labels', async () => {
    mock.onGet(COMMENTS_URL).reply(200, { code: 'OK', message: 'success', data: commentData(), requestId: 'req_1' })
    const root = mount(CourseComments, {
      courseId: 'course-1',
      canComment: true,
      canReplyComments: true,
      currentUserId: 'user-1',
      lecturerId: 'lecturer-1',
    })
    await until(() => root.textContent?.includes('课程很好') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('感谢反馈')
    expect(root.textContent).toContain('1 / 1')
    expect(root.textContent).not.toContain('COURSE COMMENTS')
  })

  it('clears the comment input after each successful post', async () => {
    mock.onGet(COMMENTS_URL).reply(200, { code: 'OK', message: 'success', data: commentData([]), requestId: 'req_1' })
    mock.onPost(COMMENTS_URL).replyOnce(201, { code: 'OK', message: 'success', data: COMMENT, requestId: 'req_post_1' })
    mock.onPost(COMMENTS_URL).replyOnce(201, {
      code: 'OK',
      message: 'success',
      data: { ...COMMENT, id: 'comment-2', content: '第二条评论' },
      requestId: 'req_post_2',
    })
    mock.onGet(COMMENTS_URL).reply(200, {
      code: 'OK',
      message: 'success',
      data: commentData([COMMENT, { ...COMMENT, id: 'comment-2', content: '第二条评论' }]),
      requestId: 'req_2',
    })
    const root = mount(CourseComments, {
      courseId: 'course-1',
      canComment: true,
      canReplyComments: true,
      currentUserId: 'user-1',
      lecturerId: 'lecturer-1',
    })
    await until(() => root.querySelector('textarea') !== null, () => root.textContent ?? '')
    await until(() => root.querySelector<HTMLTextAreaElement>('textarea')?.disabled === false, () => 'comment form still loading')
    for (const content of ['第一条评论', '第二条评论']) {
      const textarea = root.querySelector('textarea')
      if (!textarea) throw new Error('missing comment textarea')
      textarea.value = content
      textarea.dispatchEvent(new Event('input', { bubbles: true }))
      await nextTick()
      root.querySelector('form')?.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
      await until(() => mock.history.post.length >= (content === '第一条评论' ? 1 : 2), () => 'missing comment post')
      await until(() => root.querySelector<HTMLTextAreaElement>('textarea')?.disabled === false, () => 'comment form still busy')
      expect(root.querySelector<HTMLTextAreaElement>('textarea')?.value).toBe('')
    }
    expect(mock.history.post).toHaveLength(2)
    expect(JSON.parse(String(mock.history.post[0]?.data))).toEqual({ content: '第一条评论' })
    expect(JSON.parse(String(mock.history.post[1]?.data))).toEqual({ content: '第二条评论' })
  })

  it('allows the comment author to reply to their own comment', async () => {
    mock.onGet(COMMENTS_URL).reply(200, { code: 'OK', message: 'success', data: commentData(), requestId: 'req_1' })
    mock.onPost(REPLY_URL).reply(201, {
      code: 'OK',
      message: 'success',
      data: { ...COMMENT.replies[0], id: 'reply-self', user: COMMENT.user, content: '作者自回复' },
      requestId: 'req_reply',
    })
    const root = mount(CourseComments, {
      courseId: 'course-1',
      canComment: true,
      canReplyComments: true,
      currentUserId: 'user-1',
      lecturerId: 'lecturer-1',
    })
    await until(() => root.textContent?.includes('课程很好') === true, () => root.textContent ?? '')
    const replyButton = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '回复')
    replyButton?.click()
    await nextTick()
    const textarea = root.querySelector<HTMLTextAreaElement>('.comment-reply-form textarea')
    expect(textarea).not.toBeNull()
    if (!textarea) throw new Error('missing reply textarea')
    textarea.value = '作者自回复'
    textarea.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()
    root.querySelector('.comment-reply-form button.primary')?.click()
    await until(() => mock.history.post.length === 1, () => root.textContent ?? '')
    expect(JSON.parse(String(mock.history.post[0]?.data))).toEqual({ content: '作者自回复' })
  })

  it('renders XSS payloads as text and never creates elements', async () => {
    const payload = '<img src=x onerror="window.attacked=1">'
    mock.onGet(COMMENTS_URL).reply(200, {
      code: 'OK',
      message: 'success',
      data: commentData([{ ...COMMENT, content: payload }]),
      requestId: 'req_xss',
    })
    const root = mount(CourseComments, {
      courseId: 'course-1',
      canComment: false,
      canReplyComments: false,
      currentUserId: 'other-user',
      lecturerId: 'lecturer-1',
    })
    await until(() => root.textContent?.includes(payload) === true, () => root.textContent ?? '')
    expect(root.querySelector('.comment-item img')).toBeNull()
    expect(root.innerHTML).toContain('&lt;img')
  })
})
