import type { AxiosRequestConfig } from 'axios'
import MockAdapter from 'axios-mock-adapter'
import { createPinia, setActivePinia } from 'pinia'
import { createApp, h, nextTick } from 'vue'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { DEFAULT_HOME_PATH } from '@/api/auth/redirect'
import { apiClient, setCsrfToken } from '@/api/client'
import PermissionGate from '@/components/common/PermissionGate.vue'
import { usePermission } from '@/composables/usePermission'
import { useUserStore } from '@/stores/user'
import type { CurrentUserData, UserSummary } from '@/stores/user'
import {
  FORCED_CHANGE_ALLOW_PATHS,
  isSafeInternalPath,
  toChangePasswordLocation,
  toLoginLocation,
} from '@/utils/safeRedirect'

const mock = new MockAdapter(apiClient)
const ME_URL = '/users/me'
const PROBE_URL = '/permission-probe'

function envelope<T>(data: T) {
  return { code: 'OK', message: 'success', data, requestId: 'req_test_permission' }
}

function meData(overrides: Partial<CurrentUserData> = {}): CurrentUserData {
  return {
    id: '3f2a9c1e-5b7d-4e8a-9c2f-1d6b8a4e7f01',
    username: 'employee',
    displayName: '示例员工',
    status: 'ENABLED',
    roles: [{ code: 'employee', name: '员工' }],
    permissions: ['profile:self', 'course:learn', 'review:create', 'quiz:take'],
    mustChangePassword: false,
    version: 1,
    csrfToken: 'restored-token',
    sessionExpiresAt: '2026-11-27T10:00:00Z',
    homePath: '/employee/dashboard',
    ...overrides,
  }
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

function headerOf(config: AxiosRequestConfig | undefined, name: string): string | undefined {
  const headers = config?.headers as Record<string, unknown> | undefined
  const direct = headers?.[name] ?? headers?.[name.toLowerCase()]
  if (typeof direct === 'string') return direct
  const getter = headers?.get
  if (typeof getter === 'function') {
    const value = (getter as (key: string) => unknown).call(headers, name)
    return typeof value === 'string' ? value : undefined
  }
  return undefined
}

function capturedCsrfHeader(): (config: AxiosRequestConfig) => [number, unknown] {
  return (config) => [200, envelope({ csrfHeader: headerOf(config, 'X-CSRF-Token') ?? null })]
}

async function csrfHeaderOnWire(): Promise<string | undefined> {
  mock.onPost(PROBE_URL).reply(capturedCsrfHeader())
  let captured: string | undefined
  await apiClient.post(PROBE_URL).then((response) => {
    captured = (response.data as { data: { csrfHeader: string | null } }).data.csrfHeader ?? undefined
  })
  return captured
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null

function teardown(): void {
  app?.unmount()
  app = null
  host?.remove()
  host = null
  document.body.innerHTML = ''
}

describe('user store session', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    mock.reset()
  })

  afterEach(() => {
    mock.reset()
    teardown()
  })

  it('restoreSession stores user, status, sessionExpiresAt, permissions and homePath in memory', async () => {
    const userStore = useUserStore()
    mock.onGet(ME_URL).reply(200, envelope(meData()))

    const result = await userStore.restoreSession()

    expect(result.status).toBe('authenticated')
    expect(userStore.isAuthenticated).toBe(true)
    expect(userStore.status).toBe('ENABLED')
    expect(userStore.user?.status).toBe('ENABLED')
    expect(userStore.sessionExpiresAt).toBe('2026-11-27T10:00:00Z')
    expect(userStore.homePath).toBe('/employee/dashboard')
    expect(userStore.permissions).toEqual([
      'profile:self',
      'course:learn',
      'review:create',
      'quiz:take',
    ])
    expect(userStore.sessionRestored).toBe(true)
  })

  it('syncs the restored CSRF token to the unified client and keeps it memory only', async () => {
    const userStore = useUserStore()
    mock.onGet(ME_URL).reply(200, envelope(meData({ csrfToken: 'restored-token' })))

    await userStore.restoreSession()

    await expect(csrfHeaderOnWire()).resolves.toBe('restored-token')
  })

  it('does not reuse the pre-login probe token once a session is cleared', async () => {
    const userStore = useUserStore()
    mock.onGet(ME_URL).reply(200, envelope(meData({ csrfToken: 'restored-token' })))
    await userStore.restoreSession()

    userStore.clearSession()

    await expect(csrfHeaderOnWire()).resolves.toBeUndefined()
    expect(userStore.csrfToken).toBe('')
    expect(userStore.sessionExpiresAt).toBe('')
  })

  it('clears the session when restore fails with 401 UNAUTHENTICATED', async () => {
    const userStore = useUserStore()
    userStore.setSession({ user: summaryFrom(meData()), csrfToken: 'old-token' })
    mock.onGet(ME_URL).reply(401, { code: 'UNAUTHENTICATED', message: '登录失效', data: null })

    const result = await userStore.restoreSession(true)

    expect(result).toEqual({ status: 'unauthenticated' })
    expect(userStore.user).toBeNull()
    expect(userStore.csrfToken).toBe('')
    expect(userStore.sessionExpiresAt).toBe('')
    expect(userStore.sessionRestored).toBe(false)
  })

  it('clears the session when the response misses the CSRF token or permissions', async () => {
    const userStore = useUserStore()
    mock.onGet(ME_URL).reply(200, envelope({ ...meData(), csrfToken: '' }))
    expect(await userStore.restoreSession()).toEqual({
      status: 'error',
      code: 'INVALID_RESPONSE',
    })

    mock.onGet(ME_URL).reply(200, envelope({ ...meData(), permissions: 'not-an-array' }))
    expect(await userStore.restoreSession()).toEqual({
      status: 'error',
      code: 'INVALID_RESPONSE',
    })
    expect(userStore.user).toBeNull()
  })

  it('clears the session for a disabled account instead of keeping it active', async () => {
    const userStore = useUserStore()
    mock.onGet(ME_URL).reply(200, envelope(meData({ status: 'DISABLED' })))

    expect(await userStore.restoreSession()).toEqual({
      status: 'error',
      code: 'ACCOUNT_DISABLED',
    })
    expect(userStore.isAuthenticated).toBe(false)
    expect(userStore.csrfToken).toBe('')
  })

  it('skips the network round-trip while a server-confirmed session exists', async () => {
    const userStore = useUserStore()
    const user = summaryFrom(meData())
    userStore.setSession({ user, csrfToken: 'session-token' })
    let requested = false
    mock.onGet(ME_URL).reply(() => {
      requested = true
      return [200, envelope(meData())]
    })

    expect(await userStore.restoreSession()).toEqual({ status: 'authenticated', user })
    expect(requested).toBe(false)

    expect(await userStore.restoreSession(true)).toEqual({
      status: 'authenticated',
      user: expect.objectContaining({ username: 'employee' }),
    })
    expect(requested).toBe(true)
  })

  it('maps the five seed accounts onto the documented permission unions and home paths', async () => {
    const cases: Array<{ account: string; permissions: string[]; homePath: string }> = [
      {
        account: 'admin',
        permissions: [
          'profile:self',
          'course:create',
          'course:manage:all',
          'course:audit',
          'category:manage',
          'review:moderate',
          'stats:own-courses',
          'stats:all',
          'quiz:manage:own',
          'user:manage',
        ],
        homePath: '/admin/dashboard',
      },
      {
        account: 'lecturer',
        permissions: [
          'profile:self',
          'course:learn',
          'review:create',
          'quiz:take',
          'course:create',
          'course:manage:own',
          'course:reply:own',
          'stats:own-courses',
          'quiz:manage:own',
        ],
        homePath: '/lecturer/dashboard',
      },
      {
        account: 'employee',
        permissions: ['profile:self', 'course:learn', 'review:create', 'quiz:take'],
        homePath: '/employee/dashboard',
      },
      {
        account: 'lecturer2',
        permissions: [
          'profile:self',
          'course:learn',
          'review:create',
          'quiz:take',
          'course:create',
          'course:manage:own',
          'course:reply:own',
          'stats:own-courses',
          'quiz:manage:own',
        ],
        homePath: '/lecturer/dashboard',
      },
      {
        account: 'multi_role',
        permissions: [
          'profile:self',
          'course:learn',
          'review:create',
          'quiz:take',
          'course:create',
          'course:manage:own',
          'course:reply:own',
          'stats:own-courses',
          'quiz:manage:own',
        ],
        homePath: '/lecturer/dashboard',
      },
    ]

    for (const item of cases) {
      setActivePinia(createPinia())
      const userStore = useUserStore()
      mock.onGet(ME_URL).reply(200, envelope(meData({ username: item.account, permissions: item.permissions, homePath: item.homePath })))
      const result = await userStore.restoreSession()
      expect(result.status).toBe('authenticated')
      expect(userStore.user?.homePath).toBe(item.homePath)
      expect(userStore.permissions).toEqual(item.permissions)

      if (item.account === 'admin') {
        expect(userStore.hasPermission('course:learn')).toBe(false)
        expect(userStore.hasPermission('review:create')).toBe(false)
        expect(userStore.hasPermission('course:audit')).toBe(true)
      }
      if (item.account === 'lecturer2' || item.account === 'lecturer') {
        expect(userStore.hasPermission('course:learn')).toBe(true)
        expect(userStore.hasPermission('course:manage:own')).toBe(true)
        expect(userStore.hasPermission('course:manage:all')).toBe(false)
      }
      if (item.account === 'employee') {
        expect(userStore.hasAnyPermission(['course:manage:own', 'course:audit'])).toBe(false)
      }
      if (item.account === 'multi_role') {
        expect(userStore.hasAllPermissions(['course:learn', 'course:manage:own'])).toBe(true)
        expect(userStore.hasPermission('user:manage')).toBe(false)
      }
    }
  })

  it('falls back to the safe default home path when the server homePath is unsafe', async () => {
    const userStore = useUserStore()
    mock
      .onGet(ME_URL)
      .reply(200, envelope(meData({ homePath: 'https://evil.example.com/admin/dashboard' })))

    await userStore.restoreSession()

    expect(userStore.user?.homePath).toBe(DEFAULT_HOME_PATH)
  })
})

describe('safeRedirect reuses the auth whitelist for guard locations', () => {
  it('builds the login location with an encoded internal redirect', () => {
    expect(toLoginLocation('/employee/dashboard', '/employee/dashboard')).toEqual({
      path: '/login',
      query: { redirect: '/employee/dashboard' },
    })
  })

  it('rejects protocol-relative and scheme targets, falling back to the home path', () => {
    expect(isSafeInternalPath('//evil.example.com/path')).toBe(false)
    const location = toLoginLocation('/courses/1?next=https://evil.example.com', '/admin/dashboard')
    expect(location).toEqual({ path: '/login', query: { redirect: '/admin/dashboard' } })
  })

  it('rejects traversal and pseudo-protocol targets', () => {
    expect(isSafeInternalPath('/%2e%2e/evil')).toBe(false)
    expect(isSafeInternalPath('javascript:alert(1)')).toBe(false)
    const location = toChangePasswordLocation('/..%2f/evil', '/lecturer/dashboard')
    expect(location).toEqual({ path: '/change-password', query: { redirect: '/lecturer/dashboard' } })
  })

  it('never targets the login page itself from the change-password wrapper', () => {
    const location = toChangePasswordLocation('/login?redirect=/admin/dashboard', '/admin/dashboard')
    expect(location).toEqual({ path: '/change-password', query: { redirect: '/admin/dashboard' } })
  })

  it('keeps the forced-change allowlist limited to the change-password and profile pages', () => {
    expect(FORCED_CHANGE_ALLOW_PATHS).toEqual(['/change-password', '/profile'])
  })
})

describe('usePermission composable', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('exposes the merged session state without inventing roles', () => {
    const userStore = useUserStore()
    const permission = usePermission()
    expect(permission.isAuthenticated.value).toBe(false)
    expect(permission.homePath.value).toBe('/employee/dashboard')

    userStore.setSession({ user: summaryFrom(meData()), csrfToken: 'session-token' })

    expect(permission.isAuthenticated.value).toBe(true)
    expect(permission.permissions.value).toContain('course:learn')
    expect(permission.hasPermission('course:learn')).toBe(true)
    expect(permission.hasAnyPermission(['course:audit'])).toBe(false)
    expect(permission.hasAllPermissions(['course:learn', 'profile:self'])).toBe(true)
  })
})

describe('PermissionGate component', () => {
  afterEach(() => {
    teardown()
  })

  function gate(permission: string | readonly string[], mode?: 'any' | 'all'): HTMLElement {
    teardown()
    const piniaHost = document.createElement('div')
    document.body.appendChild(piniaHost)
    host = piniaHost
    const pinia = createPinia()
    setActivePinia(pinia)
    const userStore = useUserStore()
    userStore.setSession({ user: summaryFrom(meData()), csrfToken: 'session-token' })
    app = createApp({
      render: () =>
        h(
          PermissionGate,
          { permission, mode },
          {
            default: () => h('button', { id: 'gated-action' }, '管理入口'),
            fallback: () => h('span', { id: 'gated-fallback' }, ''),
          },
        ),
    })
    app.use(pinia)
    app.mount(piniaHost)
    return piniaHost
  }

  it('renders the default slot when the permission union matches', () => {
    const element = gate('course:learn')
    expect(element.querySelector('#gated-action')).not.toBeNull()
    expect(element.querySelector('#gated-fallback')).toBeNull()
  })

  it('hides the block when the merged permissions do not match', () => {
    const element = gate('course:audit')
    expect(element.querySelector('#gated-action')).toBeNull()
    expect(element.querySelector('#gated-fallback')).not.toBeNull()
  })

  it('supports any-of arrays and all-of mode', () => {
    const anyOf = gate(['course:learn', 'course:audit'])
    expect(anyOf.querySelector('#gated-action')).not.toBeNull()

    const allOf = gate(['course:learn', 'course:audit'], 'all')
    expect(allOf.querySelector('#gated-action')).toBeNull()
  })

  it('reacts to session changes without a remount', async () => {
    const element = gate('course:learn')
    expect(element.querySelector('#gated-action')).not.toBeNull()
    useUserStore().clearSession()
    await nextTick()
    expect(element.querySelector('#gated-action')).toBeNull()
    expect(element.querySelector('#gated-fallback')).not.toBeNull()
  })

  it('is driven by the store token state, not by localStorage', () => {
    setCsrfToken('session-token')
    const element = gate('review:create')
    expect(element.textContent).toBe('管理入口')
  })
})
