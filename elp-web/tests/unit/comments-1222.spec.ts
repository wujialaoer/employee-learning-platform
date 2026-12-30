import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createPinia, setActivePinia } from 'pinia'
import { createApp, h, nextTick } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import CommentReplyTree from '@/components/comment/CommentReplyTree.vue'
import AdminCommentsView from '@/pages/admin/CommentsView.vue'
import LecturerCommentsView from '@/pages/lecturer/CommentsView.vue'
import { useUserStore } from '@/stores/user'

const mock = new MockAdapter(apiClient)

function ok(data: unknown) {
  return { code: 'OK', message: 'success', data, requestId: 'req_cmt_1222' }
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null

async function mountComponent(component: any, props: Record<string, unknown> = {}): Promise<HTMLElement> {
  host = document.createElement('div')
  document.body.appendChild(host)
  const pinia = createPinia()
  setActivePinia(pinia)
  const userStore = useUserStore()
  userStore.setSession({
    user: {
      id: 'lecturer-1',
      username: 'lecturer',
      displayName: '张讲师',
      roles: [{ code: 'lecturer', name: '讲师' }],
      permissions: ['course:reply:own', 'review:moderate', 'course:manage:own'],
      mustChangePassword: false,
      version: 1,
      homePath: '/lecturer/dashboard',
    },
    csrfToken: 'csrf-token',
    sessionExpiresAt: '2026-12-30T00:00:00Z',
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/', component: { render: () => h('div') } }],
  })
  await router.push('/')
  app = createApp({ render: () => h(component, props) })
  app.use(pinia)
  app.use(ElementPlus)
  app.use(router)
  app.mount(host)
  await nextTick()
  return host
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

describe('1222 multi-level comments & restored comment management pages', () => {
  it('renders arbitrary-depth reply tree as plain text with lecturer badge', async () => {
    const root = await mountComponent(CommentReplyTree, {
      lecturerId: 'lecturer-1',
      canReply: true,
      replies: [
        {
          id: 'r1',
          user: { id: 'lecturer-1', displayName: '张讲师' },
          content: '<script>window.xss=1</script>一层回复',
          isLecturerReply: true,
          createdAt: '2026-12-25T00:00:00Z',
          replies: [
            {
              id: 'r2',
              user: { id: 'emp-1', displayName: '李员工' },
              content: '二层追问',
              isLecturerReply: false,
              createdAt: '2026-12-25T00:01:00Z',
              replies: [
                {
                  id: 'r3',
                  user: { id: 'lecturer-1', displayName: '张讲师' },
                  content: '三层解答',
                  isLecturerReply: true,
                  createdAt: '2026-12-25T00:02:00Z',
                  replies: [],
                },
              ],
            },
          ],
        },
      ],
    })

    expect(root.querySelector('script')).toBeNull()
    expect(root.textContent).toContain('<script>window.xss=1</script>一层回复')
    expect(root.textContent).toContain('二层追问')
    expect(root.textContent).toContain('三层解答')
    expect(root.querySelectorAll('.lecturer-badge')).toHaveLength(2)
  })

  it('loads lecturer own-course comments on LEC-05 (/lecturer/comments)', async () => {
    mock.onGet('/management/courses').reply(200, ok({ items: [], total: 0, page: 1, pageSize: 100, totalPages: 0 }))
    mock.onGet('/management/comments').reply(200, ok({
      items: [
        {
          id: 'c1',
          course: { id: 'course-1', title: '安全规范' },
          user: { id: 'emp-1', displayName: '李员工' },
          rating: 9,
          content: '讲解清晰',
          moderationStatus: 'VISIBLE',
          version: 0,
          replies: [],
          createdAt: '2026-12-25T00:00:00Z',
        },
      ],
      total: 1,
      page: 1,
      pageSize: 20,
      totalPages: 1,
    }))
    const root = await mountComponent(LecturerCommentsView)
    await vi.waitFor(() => expect(root.textContent).toContain('讲解清晰'))
    expect(root.textContent).toContain('安全规范')
    expect(root.textContent).toContain('回复评价')
  })

  it('loads admin comments and submits hide moderation with required reason on ADM-06 (/admin/comments)', async () => {
    mock.onGet('/management/courses').reply(200, ok({ items: [], total: 0, page: 1, pageSize: 100, totalPages: 0 }))
    mock.onGet('/admin/comments').replyOnce(200, ok({
      items: [
        {
          id: 'c1',
          course: { id: 'course-1', title: '安全规范' },
          user: { id: 'emp-1', displayName: '李员工' },
          rating: 4,
          content: '待处置评论',
          replies: [],
          moderationStatus: 'VISIBLE',
          moderationVersion: 0,
          version: 0,
          createdAt: '2026-12-25T00:00:00Z',
        },
      ],
      total: 1,
      page: 1,
      pageSize: 20,
      totalPages: 1,
    }))
    mock.onPost('/admin/comments/c1/moderation').reply(200, ok({
      moderationStatus: 'HIDDEN',
      moderationVersion: 1,
    }))
    mock.onGet('/admin/comments').reply(200, ok({
      items: [
        {
          id: 'c1',
          course: { id: 'course-1', title: '安全规范' },
          user: { id: 'emp-1', displayName: '李员工' },
          rating: 4,
          content: '待处置评论',
          replies: [],
          moderationStatus: 'HIDDEN',
          moderationVersion: 1,
          version: 0,
          createdAt: '2026-12-25T00:00:00Z',
        },
      ],
      total: 1,
      page: 1,
      pageSize: 20,
      totalPages: 1,
    }))

    const root = await mountComponent(AdminCommentsView)
    await vi.waitFor(() => expect(root.textContent).toContain('待处置评论'))

    const hideBtn = [...root.querySelectorAll('button')].find((b) => b.textContent?.trim() === '隐藏')
    hideBtn?.click()
    await nextTick()

    const dialog = document.querySelector('[role="dialog"]')!
    expect(dialog.textContent).toContain('不计入平均评分')
    const textarea = dialog.querySelector('textarea')!
    textarea.value = '违规内容'
    textarea.dispatchEvent(new Event('input', { bubbles: true }))
    dialog.querySelector<HTMLInputElement>('input[type="checkbox"]')!.click()
    await nextTick()
    const submitBtn = [...dialog.querySelectorAll('button')].find((b) => b.textContent?.includes('隐藏评论'))
    submitBtn?.click()

    await vi.waitFor(() => expect(mock.history.post).toHaveLength(1))
    expect(JSON.parse(String(mock.history.post[0]?.data))).toEqual({
      action: 'HIDE',
      reason: '违规内容',
      version: 0,
    })
    expect((mock.history.post[0]?.headers as Record<string, unknown>)['Idempotency-Key']).toBeTruthy()
  })
})
