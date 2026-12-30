import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createApp, h, nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import CourseComments from '@/components/course/CourseComments.vue'

const mock = new MockAdapter(apiClient)
const PUBLIC_URL = '/courses/course-1/comments'
const ADMIN_URL = '/admin/comments'
const MODERATION_URL = '/admin/comments/comment-1/moderation'

const PUBLIC_COMMENT = {
  id: 'comment-1',
  user: { id: 'user-1', displayName: '学员' },
  content: '课程很好',
  replies: [],
  createdAt: '2026-11-27T00:00:00Z',
  moderationStatus: 'VISIBLE' as const,
}

const ADMIN_COMMENT = {
  id: 'comment-1',
  course: { id: 'course-1', title: '课程' },
  user: { id: 'user-1', displayName: '学员' },
  content: '课程很好',
  moderationStatus: 'VISIBLE' as const,
  moderationVersion: 2,
  version: 0,
  createdAt: '2026-11-27T00:00:00Z',
}

function envelope<T>(data: T, requestId: string) {
  return { code: 'OK', message: 'success', data, requestId }
}

function pageData<T>(items: T[]) {
  return { items, total: items.length, page: 1, pageSize: 20, totalPages: 1 }
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null

function mount(props: Record<string, unknown>): HTMLElement {
  host = document.createElement('div')
  document.body.appendChild(host)
  app = createApp({ render: () => h(CourseComments as never, props) })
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

function buttonByText(root: ParentNode, label: string): HTMLButtonElement | undefined {
  return [...root.querySelectorAll('button')].find((button) => button.textContent?.trim() === label)
}

async function clickHide(root: HTMLElement): Promise<HTMLElement> {
  buttonByText(root, '隐藏')?.click()
  await nextTick()
  const dialog = root.querySelector('[role="dialog"]')
  if (!dialog) throw new Error('missing moderation dialog')
  return dialog as HTMLElement
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  mock.onGet(PUBLIC_URL).reply(200, envelope(pageData([PUBLIC_COMMENT]), 'req_public'))
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  document.body.innerHTML = ''
})

describe('course comments inline moderation', () => {
  it('hides the management toggle when the user cannot moderate', async () => {
    const root = mount({
      courseId: 'course-1',
      canComment: true,
      canReplyComments: true,
      lecturerId: 'lecturer-1',
      canModerate: false,
    })
    await until(() => root.textContent?.includes('课程很好') === true, () => root.textContent ?? '')
    expect(buttonByText(root, '管理视图（含已隐藏）')).toBeUndefined()
    expect(mock.history.get.filter((entry) => entry.url?.startsWith(ADMIN_URL))).toHaveLength(0)
  })

  it('loads the admin view and sends action, reason, version and idempotency key', async () => {
    mock.onGet(ADMIN_URL).replyOnce(200, envelope(pageData([ADMIN_COMMENT]), 'req_admin'))
    mock.onGet(ADMIN_URL).reply(200, envelope(pageData([{ ...ADMIN_COMMENT, moderationStatus: 'HIDDEN', moderationVersion: 3 }]), 'req_admin2'))
    mock.onPost(MODERATION_URL).reply(200, envelope({ moderationStatus: 'HIDDEN', moderationVersion: 3 }, 'req_post'))

    const root = mount({
      courseId: 'course-1',
      canComment: true,
      canReplyComments: true,
      lecturerId: 'lecturer-1',
      canModerate: true,
    })
    await until(() => root.textContent?.includes('课程很好') === true, () => root.textContent ?? '')

    buttonByText(root, '管理视图（含已隐藏）')?.click()
    await until(() => buttonByText(root, '隐藏') !== undefined, () => root.textContent ?? '')

    const dialog = await clickHide(root)
    buttonByText(dialog, '隐藏评论')?.click()
    await nextTick()
    expect(dialog.textContent).toContain('请填写处置原因')
    expect(mock.history.post).toHaveLength(0)

    const reason = dialog.querySelector('textarea')
    if (!reason) throw new Error('missing reason input')
    reason.value = '内容违规'
    reason.dispatchEvent(new Event('input', { bubbles: true }))
    dialog.querySelector<HTMLElement>('input[type="checkbox"]')?.click()
    await nextTick()

    buttonByText(dialog, '隐藏评论')?.click()
    await until(() => buttonByText(root, '恢复') !== undefined, () => root.textContent ?? '')

    const request = mock.history.post[0]
    expect(JSON.parse(String(request?.data))).toEqual({ action: 'HIDE', reason: '内容违规', version: 2 })
    const headers = request?.headers as Record<string, unknown>
    expect(headers['Idempotency-Key']).toEqual(expect.any(String))
  })

  it('restores a hidden comment from the management view', async () => {
    mock.onGet(ADMIN_URL).replyOnce(200, envelope(pageData([{ ...ADMIN_COMMENT, moderationStatus: 'HIDDEN', moderationVersion: 3 }]), 'req_admin'))
    mock.onGet(ADMIN_URL).reply(200, envelope(pageData([{ ...ADMIN_COMMENT, moderationVersion: 4 }]), 'req_admin2'))
    mock.onPost(MODERATION_URL).reply(200, envelope({ moderationStatus: 'VISIBLE', moderationVersion: 4 }, 'req_post'))

    const root = mount({
      courseId: 'course-1',
      canComment: true,
      canReplyComments: true,
      lecturerId: 'lecturer-1',
      canModerate: true,
    })
    await until(() => root.textContent?.includes('课程很好') === true, () => root.textContent ?? '')
    buttonByText(root, '管理视图（含已隐藏）')?.click()
    await until(() => buttonByText(root, '恢复') !== undefined, () => root.textContent ?? '')

    buttonByText(root, '恢复')?.click()
    await nextTick()
    const dialog = root.querySelector('[role="dialog"]')
    if (!dialog) throw new Error('missing moderation dialog')
    const reason = dialog.querySelector('textarea')
    if (!reason) throw new Error('missing reason input')
    reason.value = '申诉通过'
    reason.dispatchEvent(new Event('input', { bubbles: true }))
    dialog.querySelector<HTMLElement>('input[type="checkbox"]')?.click()
    await nextTick()
    buttonByText(dialog, '恢复评论')?.click()
    await until(() => mock.history.post.length === 1, () => JSON.stringify(mock.history.post))
    expect(JSON.parse(String(mock.history.post[0]?.data))).toEqual({ action: 'RESTORE', reason: '申诉通过', version: 3 })
  })

  it('refreshes the list after a version conflict without auto retry', async () => {
    mock.onGet(ADMIN_URL).replyOnce(200, envelope(pageData([ADMIN_COMMENT]), 'req_admin'))
    mock.onGet(ADMIN_URL).reply(200, envelope(pageData([{ ...ADMIN_COMMENT, moderationVersion: 5 }]), 'req_admin2'))
    mock.onPost(MODERATION_URL).reply(409, {
      code: 'VERSION_CONFLICT',
      message: 'conflict',
      data: { version: 5 },
      requestId: 'req_conflict',
    })

    const root = mount({
      courseId: 'course-1',
      canComment: true,
      canReplyComments: true,
      lecturerId: 'lecturer-1',
      canModerate: true,
    })
    await until(() => root.textContent?.includes('课程很好') === true, () => root.textContent ?? '')
    buttonByText(root, '管理视图（含已隐藏）')?.click()
    await until(() => buttonByText(root, '隐藏') !== undefined, () => root.textContent ?? '')

    const dialog = await clickHide(root)
    const reason = dialog.querySelector('textarea')
    if (!reason) throw new Error('missing reason input')
    reason.value = '违规'
    reason.dispatchEvent(new Event('input', { bubbles: true }))
    dialog.querySelector<HTMLElement>('input[type="checkbox"]')?.click()
    await nextTick()
    buttonByText(dialog, '隐藏评论')?.click()
    await until(() => root.textContent?.includes('处置版本已变化') === true, () => root.textContent ?? '')
    expect(mock.history.post).toHaveLength(1)
    expect(root.querySelector('[role="dialog"]')).toBeNull()
  })
})
