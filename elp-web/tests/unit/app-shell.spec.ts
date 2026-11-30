import MockAdapter from 'axios-mock-adapter'
import ElementPlus, { ElMessage } from 'element-plus'
import { createPinia, setActivePinia } from 'pinia'
import { createApp, h, nextTick, type VNode } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '@/App.vue'
import { clearAuthMemory } from '@/api/auth/auth'
import { apiClient, clearCsrfToken } from '@/api/client'
import { useUserStore } from '@/stores/user'

const mock = new MockAdapter(apiClient)
const LOGOUT_URL = '/auth/logout'

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null
let router: ReturnType<typeof createRouter> | null = null

async function mountApp(permissions: string[], path = '/admin/dashboard', authenticated = true) {
  host = document.createElement('div')
  document.body.appendChild(host)
  const pinia = createPinia()
  setActivePinia(pinia)
  const userStore = useUserStore()
  if (authenticated) {
    userStore.setSession({
      user: {
        id: 'user-1',
        username: 'admin',
        displayName: '平台管理员',
        roles: [{ code: 'admin', name: '管理员' }],
        permissions,
        mustChangePassword: false,
        version: 1,
        homePath: '/admin/dashboard',
      },
      csrfToken: 'session-token',
      sessionExpiresAt: '2026-11-27T10:00:00Z',
    })
  }

  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/login', name: 'login', component: { render: () => h('div') } },
      { path: '/admin/dashboard', component: { render: () => h('div') } },
      { path: '/lecturer/dashboard', component: { render: () => h('div') } },
      { path: '/employee/dashboard', component: { render: () => h('div') } },
      { path: '/profile', component: { render: () => h('div') } },
      { path: '/:pathMatch(.*)*', component: { render: () => h('div') } },
    ],
  })
  await router.push(path)
  await router.isReady()
  app = createApp({ render: (): VNode => h(App) })
  app.use(pinia)
  app.use(router)
  app.use(ElementPlus)
  app.mount(host)
  await nextTick()
  return { root: host, userStore, router }
}

function buttonByText(text: string): HTMLButtonElement | undefined {
  return [...(host?.querySelectorAll('button') ?? [])].find(
    (button) => button.textContent?.trim().includes(text),
  )
}

async function openAccountMenu(): Promise<void> {
  const trigger = host?.querySelector<HTMLButtonElement>('button[aria-label="打开账号菜单"]')
  if (!trigger) throw new Error('missing account menu trigger')
  trigger.click()
  await vi.waitFor(() => {
    expect(trigger.getAttribute('aria-expanded')).toBe('true')
  })
}

async function chooseLogout(): Promise<void> {
  await openAccountMenu()
  const item = [...document.querySelectorAll<HTMLElement>('[role="menuitem"]')].find(
    (node) => node.textContent?.includes('退出账号'),
  )
  if (!item) throw new Error('missing logout menu item')
  item.click()
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  clearAuthMemory()
  clearCsrfToken()
})

afterEach(() => {
  ElMessage.closeAll()
  app?.unmount()
  host?.remove()
  app = null
  host = null
  router = null
  document.body.innerHTML = ''
})

describe('App shell authentication and navigation', () => {
  it('keeps the global header visible on the login page', async () => {
    await mountApp([], '/login', false)

    expect(host?.querySelector('.app-header')).not.toBeNull()
    expect(host?.textContent).toContain('企业员工学习平台')
    expect(host?.querySelector('.header-login')?.getAttribute('href')).toBe('/login')
    expect(host?.querySelector('.app-subbar')?.textContent).toContain('公开页面')
    expect(host?.querySelector('.app-subbar')?.textContent).toContain('登录')
    expect(host?.querySelector('.app-footer')?.textContent).toContain('版本 V2.5')
  })

  it('filters lecturer dashboard by its own route permission for administrator-only accounts', async () => {
    await mountApp([
      'course:manage:all',
      'course:audit',
      'category:manage',
      'review:moderate',
      'stats:all',
      'user:manage',
    ])
    const trigger = buttonByText('教学管理')
    expect(trigger).toBeDefined()
    trigger?.click()
    await vi.waitFor(() => {
      expect(document.body.textContent).toContain('我的课程')
    })
    expect(document.body.textContent).not.toContain('教学工作台')
  })

  it('filters each administrator destination by the matching route permission', async () => {
    await mountApp(['user:manage'])
    const trigger = buttonByText('平台管理')
    expect(trigger).toBeDefined()
    trigger?.click()
    await vi.waitFor(() => {
      expect(document.body.textContent).toContain('用户管理')
    })
    expect(document.body.textContent).not.toContain('平台工作台')
    expect(document.body.textContent).not.toContain('全部课程')
  })

  it('exposes menu state through aria-haspopup and aria-expanded', async () => {
    await mountApp(['course:manage:own', 'course:audit'])
    const lecturer = buttonByText('教学管理')
    const admin = buttonByText('平台管理')
    const account = host?.querySelector<HTMLButtonElement>('button[aria-label="打开账号菜单"]')

    for (const trigger of [lecturer, admin, account]) {
      expect(trigger?.getAttribute('aria-haspopup')).toBe('menu')
      expect(trigger?.getAttribute('aria-expanded')).toBe('false')
    }

    lecturer?.click()
    await vi.waitFor(() => expect(lecturer.getAttribute('aria-expanded')).toBe('true'))
    lecturer?.click()
    await vi.waitFor(() => expect(lecturer.getAttribute('aria-expanded')).toBe('false'))
  })

  it('keeps the session and asks for retry when logout fails with a server error', async () => {
    mock.onPost(LOGOUT_URL).reply(500, {
      code: 'INTERNAL_ERROR',
      message: 'logout failed',
      requestId: 'req_logout_500',
    })
    const { userStore, router: appRouter } = await mountApp(['course:audit'])

    await chooseLogout()
    await vi.waitFor(() => {
      expect(document.body.textContent).toContain('退出登录失败')
    })

    expect(userStore.isAuthenticated).toBe(true)
    expect(userStore.csrfToken).toBe('session-token')
    expect(appRouter?.currentRoute.value.path).toBe('/admin/dashboard')
  })

  it('clears the session and returns to login only after logout succeeds', async () => {
    mock.onPost(LOGOUT_URL).reply(200, { code: 'OK', message: 'success', data: {}, requestId: 'req_logout_ok' })
    const { userStore, router: appRouter } = await mountApp(['course:audit'])

    await chooseLogout()
    await vi.waitFor(() => {
      expect(appRouter?.currentRoute.value.name).toBe('login')
    })

    expect(userStore.isAuthenticated).toBe(false)
    expect(userStore.csrfToken).toBe('')
    expect(appRouter?.currentRoute.value.query.reason).toBe('logout')
  })
})
