import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createPinia, setActivePinia } from 'pinia'
import { createApp, h, nextTick, type Component, type VNode } from 'vue'
import { createMemoryHistory } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { clearAuthMemory } from '@/api/auth/auth'
import { apiClient, clearCsrfToken } from '@/api/client'
import ProfileView from '@/pages/ProfileView.vue'
import { createAppRouter } from '@/router'
import { useUserStore } from '@/stores/user'
import type { CurrentUserData, UserSummary } from '@/stores/user'

const mock = new MockAdapter(apiClient)
const ME_URL = '/users/me'
const LOGOUT_URL = '/auth/logout'
const PASSWORD_URL = '/users/me/password'

class MemoryStorage implements Storage {
  private values = new Map<string, string>()

  get length(): number {
    return this.values.size
  }

  clear(): void {
    this.values.clear()
  }

  getItem(key: string): string | null {
    return this.values.get(key) ?? null
  }

  key(index: number): string | null {
    return [...this.values.keys()][index] ?? null
  }

  removeItem(key: string): void {
    this.values.delete(key)
  }

  setItem(key: string, value: string): void {
    this.values.set(key, String(value))
  }
}

const sessionStorage = new MemoryStorage()
const localStorage = new MemoryStorage()
Object.defineProperty(window, 'sessionStorage', { configurable: true, value: sessionStorage })
Object.defineProperty(window, 'localStorage', { configurable: true, value: localStorage })

const PROFILE_DATA = {
  id: '3f2a9c1e-5b7d-4e8a-9c2f-1d6b8a4e7f01',
  username: 'employee',
  displayName: '示例员工',
  status: 'ENABLED' as const,
  roles: [{ code: 'employee', name: '员工' }],
  permissions: ['profile:self', 'course:learn', 'review:create', 'quiz:take'],
  mustChangePassword: false,
  version: 3,
  createdAt: '2026-11-01T00:00:00Z',
  csrfToken: 'restored-token',
  sessionExpiresAt: '2026-11-28T10:00:00Z',
  homePath: '/employee/dashboard',
}

function envelope<T>(data: T) {
  return { code: 'OK', message: 'success', data, requestId: 'req_test_profile' }
}

function failure(code: string, message = '请求失败') {
  return { code, message, data: null, requestId: 'req_test_profile_fail' }
}

function summaryFrom(data: CurrentUserData): UserSummary {
  return {
    id: data.id,
    username: data.username,
    displayName: data.displayName,
    roles: data.roles.map((role) => ({ ...role })),
    permissions: [...data.permissions],
    mustChangePassword: data.mustChangePassword,
    version: data.version,
    homePath: data.homePath,
    status: data.status,
  }
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null
let router: ReturnType<typeof createAppRouter> | null = null

async function openPage(initial = '/profile'): Promise<HTMLElement> {
  host = document.createElement('div')
  document.body.appendChild(host)
  const pinia = createPinia()
  setActivePinia(pinia)
  const userStore = useUserStore()
  userStore.setSession({
    user: summaryFrom(PROFILE_DATA),
    csrfToken: PROFILE_DATA.csrfToken,
    sessionExpiresAt: PROFILE_DATA.sessionExpiresAt,
  })
  router = createAppRouter(createMemoryHistory())
  app = createApp({ render: (): VNode => h(ProfileView as Component) })
  app.use(pinia)
  app.use(router)
  app.use(ElementPlus)
  await router.push(initial)
  await router.isReady()
  app.mount(host)
  return host
}

function input(id: string): HTMLInputElement | null {
  return host?.querySelector<HTMLInputElement>(`#${id}`) ?? null
}

async function fill(id: string, value: string): Promise<void> {
  const field = input(id)
  if (!field) throw new Error(`missing input #${id}`)
  field.value = value
  field.dispatchEvent(new Event('input', { bubbles: true }))
  await nextTick()
}

function submitProfile(): void {
  const form = host?.querySelector('form')
  if (!form) throw new Error('missing profile form')
  form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
}

function submitPassword(): void {
  const form = host?.querySelectorAll('form')[1]
  if (!form) throw new Error('missing password form')
  form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
}

function clickButton(text: string): void {
  const button = [...(host?.querySelectorAll('button') ?? [])].find(
    (node) => node.textContent?.trim() === text,
  )
  if (!button) throw new Error(`missing button ${text}`)
  button.click()
}

function statusText(): string {
  return host?.querySelector('[role="status"][aria-live="polite"]')?.textContent ?? ''
}

async function until(check: () => boolean, describeState: () => string): Promise<void> {
  await vi.waitFor(
    () => {
      if (!check()) throw new Error(describeState())
    },
    { timeout: 3_000, interval: 20 },
  )
}

const waitStatus = (fragment: string) =>
  until(() => statusText().includes(fragment), () => `status: ${statusText()}`)

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  clearAuthMemory()
  clearCsrfToken()
  window.sessionStorage.clear()
  window.localStorage.clear()
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  router = null
  document.body.innerHTML = ''
})

describe('ProfileView', () => {
  it('loads account fields and restores the in-memory session', async () => {
    mock.onGet(ME_URL).reply(200, envelope(PROFILE_DATA))
    const root = await openPage()
    await waitStatus('个人资料已加载')

    expect(root.querySelectorAll('.page-heading')).toHaveLength(1)
    expect(root.querySelector('.profile-sidebar')).toBeNull()
    expect(root.textContent).toContain('employee')
    expect(root.textContent).toContain('员工')
    expect(root.textContent).toContain('个人资料自助')
    expect(root.textContent).toContain('课程学习')
    expect(root.textContent).toContain('评分与评论')
    expect(root.textContent).not.toContain('profile:self')
    expect(root.textContent).toContain('2026/11/28 18:00:00')
    expect(root.textContent).toContain('2026/11/01 08:00:00')
    expect(mock.history.get.filter((entry) => entry.url === ME_URL)).toHaveLength(1)
    const userStore = useUserStore()
    expect(userStore.user?.username).toBe('employee')
    expect(userStore.csrfToken).toBe('restored-token')
    expect(userStore.sessionExpiresAt).toBe(PROFILE_DATA.sessionExpiresAt)
  })

  it('ignores a delayed profile response after the session has been cleared', async () => {
    let release: (value: [number, unknown]) => void = () => undefined
    mock.onGet(ME_URL).reply(
      () =>
        new Promise<[number, unknown]>((resolve) => {
          release = resolve
        }),
    )
    await openPage()
    const userStore = useUserStore()
    userStore.clearSession()

    release([200, envelope(PROFILE_DATA)])
    await new Promise((resolve) => setTimeout(resolve, 0))

    expect(userStore.isAuthenticated).toBe(false)
    expect(userStore.user).toBeNull()
    expect(userStore.csrfToken).toBe('')
    expect(host?.textContent).not.toContain('个人资料已加载')
  })

  it('submits only displayName and the current version, then updates memory', async () => {
    mock.onGet(ME_URL).reply(200, envelope(PROFILE_DATA))
    mock.onPatch(ME_URL).reply(200, envelope({ ...PROFILE_DATA, displayName: '新名称', version: 4 }))
    await openPage()
    await waitStatus('个人资料已加载')

    await fill('profile-display-name', '新名称')
    submitProfile()
    await waitStatus('显示名称已保存')

    const request = mock.history.patch.find((entry) => entry.url === ME_URL)
    expect(JSON.parse(String(request?.data))).toEqual({ displayName: '新名称', version: 3 })
    const userStore = useUserStore()
    expect(userStore.user?.displayName).toBe('新名称')
    expect(userStore.user?.version).toBe(4)
    expect(userStore.csrfToken).toBe('restored-token')
  })

  it('keeps the draft on version conflict and reloads without auto retry', async () => {
    const latest = { ...PROFILE_DATA, displayName: '服务器最新', version: 4 }
    mock
      .onGet(ME_URL)
      .replyOnce(200, envelope(PROFILE_DATA))
      .onGet(ME_URL)
      .reply(200, envelope(latest))
    mock.onPatch(ME_URL).reply(409, failure('VERSION_CONFLICT', '版本冲突'))
    await openPage()
    await waitStatus('个人资料已加载')

    await fill('profile-display-name', '我的草稿')
    submitProfile()
    await waitStatus('数据已被他人修改')

    expect(input('profile-display-name')?.value).toBe('我的草稿')
    clickButton('重新加载最新资料')
    await waitStatus('已加载最新资料')

    expect(input('profile-display-name')?.value).toBe('我的草稿')
    expect(host?.textContent).toContain('服务端当前显示名称：服务器最新')
    expect(mock.history.patch.filter((entry) => entry.url === ME_URL)).toHaveLength(1)
    expect(useUserStore().user?.version).toBe(4)
  })

  it('validates an empty display name without calling the API', async () => {
    mock.onGet(ME_URL).reply(200, envelope(PROFILE_DATA))
    await openPage()
    await waitStatus('个人资料已加载')

    await fill('profile-display-name', '   ')
    submitProfile()
    await until(() => host?.textContent?.includes('请输入显示名称。') === true, () => host?.textContent ?? '')

    expect(mock.history.patch).toHaveLength(0)
  })

  it('reuses the password form and applies the rotated CSRF token', async () => {
    mock.onGet(ME_URL).reply(200, envelope(PROFILE_DATA))
    mock.onPost(PASSWORD_URL).reply(200, envelope({
      csrfToken: 'rotated-token',
      sessionExpiresAt: '2026-11-28T12:00:00Z',
      mustChangePassword: false,
    }))
    await openPage()
    await waitStatus('个人资料已加载')

    await fill('change-current-password', 'Passw0rd!')
    await fill('change-new-password', 'NewPass123')
    await fill('change-confirm-password', 'NewPass123')
    submitPassword()
    await waitStatus('密码修改成功')

    const request = mock.history.post.find((entry) => entry.url === PASSWORD_URL)
    expect(JSON.parse(String(request?.data))).toEqual({
      currentPassword: 'Passw0rd!',
      newPassword: 'NewPass123',
    })
    expect(useUserStore().csrfToken).toBe('rotated-token')
    expect(useUserStore().sessionExpiresAt).toBe('2026-11-28T12:00:00Z')
  })

  it('logs out, clears only platform user data and returns to login', async () => {
    mock.onGet(ME_URL).reply(200, envelope(PROFILE_DATA))
    mock.onPost(LOGOUT_URL).reply(200, envelope({}))
    window.sessionStorage.setItem('elp:learning:sessionKey', 'old-session')
    window.sessionStorage.setItem('other-app:keep', 'keep')
    window.localStorage.setItem('elp:progress:pending:user-1', 'old-event')
    window.localStorage.setItem('other-app:keep', 'keep')
    await openPage()
    await waitStatus('个人资料已加载')

    clickButton('退出登录')
    await until(() => router?.currentRoute.value.path === '/login', () => String(router?.currentRoute.value.fullPath))

    expect(mock.history.post.filter((entry) => entry.url === LOGOUT_URL)).toHaveLength(1)
    expect(useUserStore().isAuthenticated).toBe(false)
    expect(useUserStore().csrfToken).toBe('')
    expect(window.sessionStorage.getItem('elp:learning:sessionKey')).toBeNull()
    expect(window.localStorage.getItem('elp:progress:pending:user-1')).toBeNull()
    expect(window.sessionStorage.getItem('other-app:keep')).toBe('keep')
    expect(window.localStorage.getItem('other-app:keep')).toBe('keep')
  })

  it('clears the session and redirects with an internal target when restore expires', async () => {
    mock.onGet(ME_URL).reply(401, failure('UNAUTHENTICATED', '登录失效'))
    await openPage()
    await until(() => router?.currentRoute.value.path === '/login', () => String(router?.currentRoute.value.fullPath))

    expect(useUserStore().isAuthenticated).toBe(false)
    expect(router?.currentRoute.value.query.redirect).toBe('/profile')
  })
})
