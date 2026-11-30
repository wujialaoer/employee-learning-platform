import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createApp, h, nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import CommentsView from '@/pages/admin/CommentsView.vue'

const mock = new MockAdapter(apiClient)
const COMMENTS_URL = '/admin/comments'
const COURSES_URL = '/management/courses'

const COMMENT = {
  id: 'comment-1',
  course: { id: 'course-1', title: '课程' },
  user: { id: 'user-1', displayName: '学员' },
  content: '课程很好',
  moderationStatus: 'VISIBLE' as const,
  moderationVersion: 2,
  version: 0,
  createdAt: '2026-11-27T00:00:00Z',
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
    data: { items: [{ courseId: 'course-1', courseTitle: '课程' }], total: 1, page: 1, pageSize: 100, totalPages: 1 },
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

describe('admin comments', () => {
  it('requires reason and confirmation, then sends moderation version and idempotency key', async () => {
    mock.onGet(COMMENTS_URL).replyOnce(200, { code: 'OK', message: 'success', data: listData(), requestId: 'req_1' })
    const hidden = { ...COMMENT, moderationStatus: 'HIDDEN' as const, moderationVersion: 3 }
    mock.onGet(COMMENTS_URL).reply(200, { code: 'OK', message: 'success', data: listData([hidden]), requestId: 'req_2' })
    mock.onPost('/admin/comments/comment-1/moderation').reply(200, {
      code: 'OK',
      message: 'success',
      data: { moderationStatus: 'HIDDEN', moderationVersion: 3 },
      requestId: 'req_post',
    })
    const root = mount()
    await until(() => root.textContent?.includes('课程很好') === true, () => root.textContent ?? '')
    const hideButton = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '隐藏评论')
    hideButton?.click()
    await nextTick()
    const dialog = root.querySelector('[role="dialog"]')
    if (!dialog) throw new Error('missing dialog')
    const submit = [...dialog.querySelectorAll('button')].find((button) => button.textContent?.trim() === '隐藏评论')
    submit?.click()
    await nextTick()
    expect(dialog.textContent).toContain('请填写处置原因')
    expect(mock.history.post).toHaveLength(0)

    const reason = dialog.querySelector('textarea')
    if (!reason) throw new Error('missing reason')
    reason.value = '内容违规'
    reason.dispatchEvent(new Event('input', { bubbles: true }))
    const checkbox = dialog.querySelector('input[type="checkbox"]')
    if (!checkbox) throw new Error('missing confirmation')
    checkbox.click()
    await nextTick()
    submit?.click()
    await until(() => root.textContent?.includes('已隐藏') === true, () => root.textContent ?? '')
    const request = mock.history.post[0]
    expect(JSON.parse(String(request?.data))).toEqual({ action: 'HIDE', reason: '内容违规', version: 2 })
    const headers = request?.headers as Record<string, unknown>
    expect(headers['Idempotency-Key']).toEqual(expect.any(String))
  })

  it('refreshes after a version conflict without auto retry', async () => {
    mock.onGet(COMMENTS_URL).replyOnce(200, { code: 'OK', message: 'success', data: listData(), requestId: 'req_1' })
    const latest = { ...COMMENT, moderationVersion: 3 }
    mock.onGet(COMMENTS_URL).reply(200, { code: 'OK', message: 'success', data: listData([latest]), requestId: 'req_2' })
    mock.onPost('/admin/comments/comment-1/moderation').reply(409, {
      code: 'VERSION_CONFLICT',
      message: 'conflict',
      data: { version: 3 },
      requestId: 'req_conflict',
    })
    const root = mount()
    await until(() => root.textContent?.includes('课程很好') === true, () => root.textContent ?? '')
    const hideButton = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '隐藏评论')
    hideButton?.click()
    await nextTick()
    const dialog = root.querySelector('[role="dialog"]')
    if (!dialog) throw new Error('missing dialog')
    const reason = dialog.querySelector('textarea')
    if (!reason) throw new Error('missing reason')
    reason.value = '违规'
    reason.dispatchEvent(new Event('input', { bubbles: true }))
    const checkbox = dialog.querySelector('input[type="checkbox"]')
    checkbox?.click()
    await nextTick()
    const submit = [...dialog.querySelectorAll('button')].find((button) => button.textContent?.trim() === '隐藏评论')
    submit?.click()
    await until(() => root.textContent?.includes('处置版本已变化') === true, () => root.textContent ?? '')
    expect(mock.history.post).toHaveLength(1)
    expect(root.querySelector('[role="dialog"]')).toBeNull()
  })

  it('renders XSS payloads as text and has no delete action', async () => {
    const payload = '<img src=x onerror="window.attacked=1">'
    mock.onGet(COMMENTS_URL).reply(200, {
      code: 'OK',
      message: 'success',
      data: listData([{ ...COMMENT, content: payload }]),
      requestId: 'req_xss',
    })
    const root = mount()
    await until(() => root.textContent?.includes(payload) === true, () => root.textContent ?? '')
    expect(root.querySelector('.comment-card img')).toBeNull()
    expect(root.textContent).not.toContain('删除评论')
  })

  it('loads every page of course filter options', async () => {
    mock.onGet(COMMENTS_URL).reply(200, { code: 'OK', message: 'success', data: listData(), requestId: 'req_comments' })
    mock.onGet(COURSES_URL).reply((config) => {
      const page = Number(new URLSearchParams(config.params).get('page') ?? '1')
      return [200, {
        code: 'OK',
        message: 'success',
        data: {
          items: [{ courseId: `course-${page}`, courseTitle: page === 1 ? '课程一' : '课程二' }],
          total: 2, page, pageSize: 100, totalPages: 2,
        },
        requestId: `req_courses_${page}`,
      }]
    })
    const root = mount()
    await until(() => mock.history.get.filter((request) => request.url === COURSES_URL).length === 2, () => 'course options were not paginated')
    const requests = mock.history.get.filter((request) => request.url === COURSES_URL)
    expect(requests.map((request) => Object.fromEntries(request.params ?? []).page)).toEqual(['1', '2'])
    const courseSelect = root.querySelector<HTMLElement>('.filter-grid .el-select')
    courseSelect?.querySelector<HTMLInputElement>('input')?.click()
    await nextTick()
    expect(document.body.textContent).toContain('课程二')
  })

  it('shows course option failures and retries without clearing existing options', async () => {
    mock.onGet(COMMENTS_URL).reply(200, { code: 'OK', message: 'success', data: listData(), requestId: 'req_comments' })
    let attempts = 0
    mock.onGet(COURSES_URL).reply(() => {
      attempts += 1
      if (attempts === 1) return Promise.reject(new Error('Network Error'))
      return [200, {
        code: 'OK',
        message: 'success',
        data: { items: [{ courseId: 'course-1', courseTitle: '课程一' }], total: 1, page: 1, pageSize: 100, totalPages: 1 },
        requestId: 'req_courses_retry',
      }]
    })
    const root = mount()
    await until(() => root.textContent?.includes('课程筛选选项加载失败') === true, () => root.textContent ?? '')
    const retry = [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === '重试课程选项')
    expect(retry).toBeDefined()
    retry?.click()
    await until(() => root.textContent?.includes('课程筛选选项加载失败') === false, () => root.textContent ?? '')
    expect(mock.history.get.filter((request) => request.url === COURSES_URL)).toHaveLength(2)
  })
})
