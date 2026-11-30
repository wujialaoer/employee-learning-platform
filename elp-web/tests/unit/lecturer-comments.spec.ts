import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createApp, h, nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import CommentsView from '@/pages/lecturer/CommentsView.vue'

const mock = new MockAdapter(apiClient)
const COMMENTS_URL = '/management/comments'
const COURSES_URL = '/management/courses'

const COMMENT = {
  id: 'comment-1',
  course: { id: 'course-1', title: '本人课程' },
  user: { id: 'user-1', displayName: '学员' },
  content: '课程很好',
  moderationStatus: 'VISIBLE' as const,
  version: 0,
  replies: [],
  createdAt: '2026-11-27T00:00:00Z',
}

const REPLY = {
  id: 'reply-1',
  user: { id: 'lecturer-1', displayName: '讲师' },
  content: '感谢反馈',
  createdAt: '2026-11-28T00:00:00Z',
}

function listData(items: unknown[] = [COMMENT]) {
  return { items, total: items.length, page: 1, pageSize: 20, totalPages: 1 }
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null

function mount(): HTMLElement {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(CommentsView) })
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

describe('lecturer comments', () => {
  it('loads own comments and creates multiple replies', async () => {
    mock.onGet(COMMENTS_URL).replyOnce(200, { code: 'OK', message: 'success', data: listData(), requestId: 'req_1' })
    mock.onGet(COMMENTS_URL).reply(200, {
      code: 'OK',
      message: 'success',
      data: listData([{ ...COMMENT, replies: [REPLY, { ...REPLY, id: 'reply-2', content: '第二条回复' }] }]),
      requestId: 'req_2',
    })
    mock.onPost('/management/comments/comment-1/replies').reply(201, {
      code: 'OK',
      message: 'success',
      data: REPLY,
      requestId: 'req_post',
    })
    const root = mount()
    await until(() => root.textContent?.includes('课程很好') === true, () => root.textContent ?? '')
    expect(root.querySelector('.comment-filter-panel .filter-toolbar')).not.toBeNull()
    expect(root.querySelector('.comment-list-panel .comment-card')).not.toBeNull()
    const replyButton = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '添加回复')
    replyButton?.click()
    await nextTick()
    const textarea = root.querySelector('textarea')
    if (!textarea) throw new Error('missing reply editor')
    textarea.value = '感谢反馈'
    textarea.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()
    const saveButton = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '发布回复')
    saveButton?.click()
    await until(() => root.textContent?.includes('第二条回复') === true, () => root.textContent ?? '')
    expect(JSON.parse(String(mock.history.post[0]?.data))).toEqual({ content: '感谢反馈' })
  })

  it('renders hidden status and XSS payloads as text', async () => {
    const payload = '<img src=x onerror="window.attacked=1">'
    mock.onGet(COMMENTS_URL).reply(200, {
      code: 'OK',
      message: 'success',
      data: listData([{ ...COMMENT, content: payload, moderationStatus: 'HIDDEN' }]),
      requestId: 'req_xss',
    })
    const root = mount()
    await until(() => root.textContent?.includes(payload) === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('已隐藏')
    expect(root.querySelector('.comment-card img')).toBeNull()
  })
})
