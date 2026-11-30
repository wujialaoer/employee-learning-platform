import MockAdapter from 'axios-mock-adapter'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { createMemoryHistory } from 'vue-router'

import { apiClient } from '@/api/client'
import { createAppRouter, routes } from '@/router'
import { useUserStore } from '@/stores/user'
import type { CurrentUserData, UserSummary } from '@/stores/user'

const mock = new MockAdapter(apiClient)
const ME_URL = '/users/me'

function envelope<T>(data: T) {
  return { code: 'OK', message: 'success', data, requestId: 'req_test_router' }
}

function failure(code: string) {
  return { code, message: '请求失败', data: null, requestId: 'req_test_router_fail' }
}

/** API §3.1 角色权限并集口径的种子权限表（与后端 `permissions_for_roles` 同口径）。 */
const ROLE_PERMISSIONS: Record<string, string[]> = {
  admin: [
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
  lecturer: [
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
  employee: ['profile:self', 'course:learn', 'review:create', 'quiz:take'],
}

function union(...codes: string[]): string[] {
  const granted = new Set<string>()
  for (const code of codes) ROLE_PERMISSIONS[code]?.forEach((item) => granted.add(item))
  return [...granted]
}

interface AccountSpec {
  username: string
  roleCodes: string[]
  homePath: string
}

const ACCOUNTS: Record<string, AccountSpec> = {
  admin: { username: 'admin', roleCodes: ['admin'], homePath: '/admin/dashboard' },
  lecturer: { username: 'lecturer', roleCodes: ['lecturer'], homePath: '/lecturer/dashboard' },
  employee: { username: 'employee', roleCodes: ['employee'], homePath: '/employee/dashboard' },
  lecturer2: { username: 'lecturer2', roleCodes: ['lecturer'], homePath: '/lecturer/dashboard' },
  multi_role: {
    username: 'multi_role',
    roleCodes: ['lecturer', 'employee'],
    homePath: '/lecturer/dashboard',
  },
}

function meData(
  account: keyof typeof ACCOUNTS,
  overrides: Partial<CurrentUserData> = {},
): CurrentUserData {
  const spec = ACCOUNTS[account]
  return {
    id: `10000000-0000-4000-8000-0000000000${Object.keys(ACCOUNTS).indexOf(account) + 11}`,
    username: spec.username,
    displayName: `示例-${spec.username}`,
    status: 'ENABLED',
    roles: spec.roleCodes.map((code) => ({ code, name: code })),
    permissions: union(...spec.roleCodes),
    mustChangePassword: false,
    version: 1,
    csrfToken: `restored-token-${spec.username}`,
    sessionExpiresAt: '2026-11-27T10:00:00Z',
    homePath: spec.homePath,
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

function seedAccount(
  account: keyof typeof ACCOUNTS,
  overrides: Partial<CurrentUserData> = {},
): UserSummary {
  const userStore = useUserStore()
  const data = meData(account, overrides)
  const user = summaryFrom(data)
  userStore.setSession({ user, csrfToken: data.csrfToken, sessionExpiresAt: data.sessionExpiresAt })
  return user
}

describe('router guard', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    mock.reset()
    mock.resetHistory()
    window.sessionStorage.clear()
  })

  afterEach(() => {
    mock.reset()
  })

  it('forces unauthenticated root visits to restore the session and open login', async () => {
    mock.onGet(ME_URL).reply(401, failure('UNAUTHENTICATED'))
    const router = createAppRouter(createMemoryHistory())

    await router.push('/')
    await router.isReady()

    expect(router.currentRoute.value.name).toBe('login')
    expect(router.currentRoute.value.query.redirect).toBe('/')
    expect(mock.history.get ?? []).toHaveLength(1)
  })

  it('sends an authenticated root visit to the server-provided home path', async () => {
    mock.onGet(ME_URL).reply(200, envelope(meData('admin')))
    const router = createAppRouter(createMemoryHistory())

    await router.push('/')
    await router.isReady()

    expect(router.currentRoute.value.path).toBe('/admin/dashboard')
    expect(useUserStore().user?.username).toBe('admin')
  })

  it('restores the server session before opening a protected route after refresh', async () => {
    mock.onGet(ME_URL).reply(200, envelope(meData('employee')))
    const router = createAppRouter(createMemoryHistory())

    await router.push('/employee/dashboard')
    await router.isReady()

    expect(router.currentRoute.value.name).toBe('employee-dashboard')
    const userStore = useUserStore()
    expect(userStore.user?.username).toBe('employee')
    expect(userStore.status).toBe('ENABLED')
    expect(userStore.sessionExpiresAt).toBe('2026-11-27T10:00:00Z')
    expect(userStore.homePath).toBe('/employee/dashboard')
    expect(userStore.permissions).toContain('course:learn')
    expect(userStore.csrfToken).toBe('restored-token-employee')
  })

  it('restores the server session before opening the profile route after refresh', async () => {
    mock.onGet(ME_URL).reply(200, envelope(meData('employee')))
    const router = createAppRouter(createMemoryHistory())

    await router.push('/profile')
    await router.isReady()

    expect(router.currentRoute.value.name).toBe('profile')
    expect(useUserStore().user?.username).toBe('employee')
    expect(useUserStore().hasPermission('profile:self')).toBe(true)
  })

  it('applies the forced-password whitelist immediately after restoring a business deep link', async () => {
    mock.onGet(ME_URL).reply(200, envelope(meData('employee', { mustChangePassword: true })))
    const router = createAppRouter(createMemoryHistory())
    const target = '/courses/course-1/learn?position=120#video'

    await router.push(target)
    await router.isReady()

    expect(router.currentRoute.value.path).toBe('/change-password')
    expect(router.currentRoute.value.query.redirect).toBe(target)
    expect(useUserStore().mustChangePassword).toBe(true)
    expect(mock.history.get).toHaveLength(1)
  })

  it.each([
    ['/change-password', 'change-password'],
    ['/profile', 'profile'],
  ] as const)('keeps %s reachable when the restored session requires a password change', async (path, name) => {
    mock.onGet(ME_URL).reply(200, envelope(meData('employee', { mustChangePassword: true })))
    const router = createAppRouter(createMemoryHistory())

    await router.push(path)
    await router.isReady()

    expect(router.currentRoute.value.name).toBe(name)
    expect(useUserStore().mustChangePassword).toBe(true)
    expect(mock.history.get).toHaveLength(1)
  })

  it('restores an administrator session before opening an audit deep link', async () => {
    mock.onGet(ME_URL).reply(200, envelope(meData('admin')))
    const router = createAppRouter(createMemoryHistory())

    await router.push('/admin/courses/course-1/audit')
    await router.isReady()

    expect(router.currentRoute.value.name).toBe('admin-course-audit')
    expect(useUserStore().user?.username).toBe('admin')
  })

  it('sends no /users/me probe when a login session already exists', async () => {
    seedAccount('employee')
    mock.onGet(ME_URL).reply(200, envelope(meData('employee')))
    const router = createAppRouter(createMemoryHistory())

    await router.push('/employee/dashboard')
    await router.isReady()

    expect(router.currentRoute.value.name).toBe('employee-dashboard')
    expect(mock.history.get ?? []).toHaveLength(0)
  })

  it('routes an unauthenticated protected visit to login with an internal redirect', async () => {
    mock.onGet(ME_URL).reply(401, failure('UNAUTHENTICATED'))
    const router = createAppRouter(createMemoryHistory())

    await router.push('/employee/dashboard')
    await router.isReady()

    expect(router.currentRoute.value.name).toBe('login')
    expect(router.currentRoute.value.query.redirect).toBe('/employee/dashboard')
    const userStore = useUserStore()
    expect(userStore.isAuthenticated).toBe(false)
    expect(userStore.csrfToken).toBe('')
  })

  it('falls back to the default home path when the redirect query carries an external target', async () => {
    mock.onGet(ME_URL).reply(401, failure('UNAUTHENTICATED'))
    const router = createAppRouter(createMemoryHistory())

    await router.push('/employee/dashboard?next=https://evil.example.com/pawn')
    await router.isReady()

    expect(router.currentRoute.value.name).toBe('login')
    expect(router.currentRoute.value.query.redirect).toBe('/employee/dashboard')
    expect(String(router.currentRoute.value.query.redirect)).not.toContain('evil')
  })

  it('clears untrusted state when /users/me returns a malformed payload', async () => {
    mock
      .onGet(ME_URL)
      .reply(200, envelope({ ...meData('employee'), csrfToken: '' }))
    const router = createAppRouter(createMemoryHistory())

    await router.push('/admin/dashboard')
    await router.isReady()

    expect(router.currentRoute.value.name).toBe('login')
    expect(router.currentRoute.value.query.redirect).toBe('/admin/dashboard')
    const userStore = useUserStore()
    expect(userStore.user).toBeNull()
    expect(userStore.csrfToken).toBe('')
    expect(userStore.sessionExpiresAt).toBe('')
    expect(userStore.sessionRestored).toBe(false)
  })

  it.each([
    [500, 'INTERNAL_ERROR'],
    [503, 'SERVICE_UNAVAILABLE'],
    [429, 'RATE_LIMITED'],
  ])('keeps session state and learning data when restore returns HTTP %s', async (status, code) => {
    window.sessionStorage.setItem('elp:learning:sessionKey', 'active-session')
    mock.onGet(ME_URL).reply(status, { ...failure(code), requestId: `req_${status}` })
    const router = createAppRouter(createMemoryHistory())

    await router.push('/admin/dashboard')
    await router.isReady()

    expect(router.currentRoute.value.name).toBe('network-error')
    expect(router.currentRoute.value.query.redirect).toBe('/admin/dashboard')
    expect(useUserStore().sessionRestored).toBe(false)
    expect(window.sessionStorage.getItem('elp:learning:sessionKey')).toBe('active-session')
  })

  it('coalesces concurrent session restores into one request', async () => {
    let release: (value: [number, unknown]) => void = () => undefined
    mock.onGet(ME_URL).reply(
      () =>
        new Promise<[number, unknown]>((resolve) => {
          release = resolve
        }),
    )
    const userStore = useUserStore()

    const first = userStore.restoreSession()
    const second = userStore.restoreSession()
    await vi.waitFor(() => expect(mock.history.get).toHaveLength(1))

    release([200, envelope(meData('employee'))])
    const [firstResult, secondResult] = await Promise.all([first, second])

    expect(firstResult.status).toBe('authenticated')
    expect(secondResult.status).toBe('authenticated')
    expect(userStore.user?.username).toBe('employee')
    expect(mock.history.get).toHaveLength(1)
  })

  it('does not let a stale restore overwrite a newer session', async () => {
    let release: (value: [number, unknown]) => void = () => undefined
    mock.onGet(ME_URL).reply(
      () =>
        new Promise<[number, unknown]>((resolve) => {
          release = resolve
        }),
    )
    const userStore = useUserStore()
    const pendingRestore = userStore.restoreSession()
    const newerUser = summaryFrom(meData('admin'))
    userStore.setSession({
      user: newerUser,
      csrfToken: 'new-session-token',
      sessionExpiresAt: '2026-11-27T12:00:00Z',
    })

    release([200, envelope(meData('employee'))])
    const result = await pendingRestore

    expect(result).toEqual({ status: 'authenticated', user: newerUser })
    expect(userStore.user?.username).toBe('admin')
    expect(userStore.csrfToken).toBe('new-session-token')
  })

  it('routes a network failure during restore to the retry page without clearing state', async () => {
    mock.onGet(ME_URL).networkError()
    const router = createAppRouter(createMemoryHistory())

    await router.push('/admin/dashboard')
    await router.isReady()

    expect(router.currentRoute.value.name).toBe('network-error')
    expect(router.currentRoute.value.query.redirect).toBe('/admin/dashboard')
    const userStore = useUserStore()
    // 网络错误不等同于未登录：会话 Cookie 仍有效，内存态不得被清理。
    expect(userStore.sessionRestored).toBe(false)
  })

  it('sends a logged-in visitor of /login to the server home path', async () => {
    seedAccount('admin')
    const router = createAppRouter(createMemoryHistory())

    await router.push('/login')
    await router.isReady()

    expect(router.currentRoute.value.path).toBe('/admin/dashboard')
  })

  describe('five seed accounts: landing and route matrix', () => {
    const matrix: Array<[keyof typeof ACCOUNTS, Record<string, string>]> = [
      ['admin', { '/admin/dashboard': 'admin-dashboard', '/employee/dashboard': 'forbidden', '/lecturer/dashboard': 'forbidden' }],
      ['lecturer', { '/lecturer/dashboard': 'lecturer-dashboard', '/employee/dashboard': 'employee-dashboard', '/admin/dashboard': 'forbidden' }],
      ['employee', { '/employee/dashboard': 'employee-dashboard', '/lecturer/dashboard': 'forbidden', '/admin/dashboard': 'forbidden' }],
      ['lecturer2', { '/lecturer/dashboard': 'lecturer-dashboard', '/employee/dashboard': 'employee-dashboard', '/admin/dashboard': 'forbidden' }],
      ['multi_role', { '/lecturer/dashboard': 'lecturer-dashboard', '/employee/dashboard': 'employee-dashboard', '/admin/dashboard': 'forbidden' }],
    ]

    it.each(matrix)('%s visits each dashboard according to the permission union', async (account, expected) => {
      mock.onGet(ME_URL).reply(200, envelope(meData(account)))
      const router = createAppRouter(createMemoryHistory())

      await router.push(ACCOUNTS[account].homePath)
      await router.isReady()
      expect(router.currentRoute.value.name).toBe(expected[ACCOUNTS[account].homePath])

      for (const [path, name] of Object.entries(expected)) {
        await router.push(path)
        expect(router.currentRoute.value.name).toBe(name)
      }
    })

    it('keeps the forbidden target in the query and the 403 view reachable', async () => {
      seedAccount('employee')
      const router = createAppRouter(createMemoryHistory())

      await router.push('/admin/dashboard')
      await router.isReady()

      expect(router.currentRoute.value.name).toBe('forbidden')
      expect(router.currentRoute.value.path).toBe('/403')
      expect(router.currentRoute.value.query.from).toBe('/admin/dashboard')
    })

    it('lets a lecturer2 account use learner permissions', () => {
      const user = seedAccount('lecturer2')
      const userStore = useUserStore()
      expect(user.permissions).toContain('course:learn')
      expect(userStore.hasPermission('course:learn')).toBe(true)
      expect(userStore.hasPermission('course:manage:own')).toBe(true)
      expect(userStore.hasPermission('course:audit')).toBe(false)
    })

    it('excludes learner permissions for admin-only accounts', () => {
      seedAccount('admin')
      const userStore = useUserStore()
      expect(userStore.hasPermission('course:learn')).toBe(false)
      expect(userStore.hasPermission('review:create')).toBe(false)
      expect(userStore.hasAnyPermission(['course:audit', 'stats:all'])).toBe(true)
    })

    it('unions lecturer and employee permissions for multi_role', () => {
      seedAccount('multi_role')
      const userStore = useUserStore()
      expect(userStore.hasAllPermissions(['course:learn', 'course:manage:own', 'review:create'])).toBe(true)
      expect(userStore.hasPermission('course:audit')).toBe(false)
    })
  })

  describe('forced password change', () => {
    it('redirects business deep links to the change-password page with the original target', async () => {
      seedAccount('employee', { mustChangePassword: true })
      const router = createAppRouter(createMemoryHistory())

      await router.push('/employee/dashboard')
      await router.isReady()

      expect(router.currentRoute.value.path).toBe('/change-password')
      expect(router.currentRoute.value.query.redirect).toBe('/employee/dashboard')
    })

    it('redirects a registered P1 quiz deep link to the change-password page', async () => {
      seedAccount('employee', { mustChangePassword: true })
      const router = createAppRouter(createMemoryHistory())

      await router.push('/quizzes')
      await router.isReady()

      expect(router.currentRoute.value.path).toBe('/change-password')
      expect(router.currentRoute.value.query.redirect).toBe('/quizzes')
    })

    it('keeps /change-password and the auth pages reachable', async () => {
      seedAccount('employee', { mustChangePassword: true })
      const router = createAppRouter(createMemoryHistory())

      await router.push('/change-password')
      await router.isReady()
      expect(router.currentRoute.value.name).toBe('change-password')

      await router.push('/profile')
      expect(router.currentRoute.value.name).toBe('profile')

      await router.push('/403')
      expect(router.currentRoute.value.name).toBe('forbidden')
    })
  })

  describe('implemented P1 routes', () => {
    it('registers user management and quiz routes while retaining the catch-all', () => {
      const paths = routes.map((route) => route.path)
      expect(paths).toContain('/quizzes')
      expect(paths).toContain('/quizzes/attempts/:attemptId')
      expect(paths).toContain('/admin/users')
      expect(paths).toContain('/profile')
      expect(paths).not.toContain('/lecturer/comments')
      expect(paths).not.toContain('/admin/comments')
      expect(paths).toContain('/:pathMatch(.*)*')
    })

    it('opens user management for an administrator session', async () => {
      seedAccount('admin')
      const router = createAppRouter(createMemoryHistory())

      await router.push('/admin/users')
      await router.isReady()

      expect(router.currentRoute.value.name).toBe('admin-users')
    })

    it.each(['lecturer', 'employee'] as const)('denies %s access to user management', async (account) => {
      seedAccount(account)
      const router = createAppRouter(createMemoryHistory())

      await router.push('/admin/users')
      await router.isReady()

      expect(router.currentRoute.value.name).toBe('forbidden')
      expect(router.currentRoute.value.query.from).toBe('/admin/users')
    })

    it.each(['lecturer', 'employee'] as const)('allows %s to open the quiz center', async (account) => {
      seedAccount(account)
      const router = createAppRouter(createMemoryHistory())

      await router.push('/quizzes')
      await router.isReady()

      expect(router.currentRoute.value.name).toBe('quiz-center')
    })

    it('denies quiz access to an administrator without learner permissions', async () => {
      seedAccount('admin')
      const router = createAppRouter(createMemoryHistory())

      await router.push('/quizzes')
      await router.isReady()

      expect(router.currentRoute.value.name).toBe('forbidden')
      expect(router.currentRoute.value.query.from).toBe('/quizzes')
    })

    it.each(['/quizzes', '/quizzes/attempts/abcd-1234'])('restores the session before opening protected quiz path %s', async (path) => {
      mock.onGet(ME_URL).reply(401, failure('UNAUTHENTICATED'))
      const router = createAppRouter(createMemoryHistory())

      await router.push(path)
      await router.isReady()

      expect(router.currentRoute.value.name).toBe('login')
      expect(router.currentRoute.value.query.redirect).toBe(path)
      expect(mock.history.get ?? []).toHaveLength(1)
    })

    it('keeps unknown P2 paths on the 404 view', async () => {
      const router = createAppRouter(createMemoryHistory())

      await router.push('/announcements')
      await router.isReady()

      expect(router.currentRoute.value.name).toBe('not-found')
      expect(router.currentRoute.value.path).toBe('/404')
      expect(mock.history.get ?? []).toHaveLength(0)
    })

    it.each(['/admin/courses', '/admin/categories', '/admin/courses/course-1/audit', '/admin/statistics', '/lecturer/statistics'])(
      'guards administrator path %s from employees',
      async (path) => {
        seedAccount('employee')
        const router = createAppRouter(createMemoryHistory())

        await router.push(path)
        await router.isReady()

        expect(router.currentRoute.value.name).toBe('forbidden')
        expect(router.currentRoute.value.query.from).toBe(path)
      },
    )

    it('keeps lecturer-only statistics scope out of the administrator page', async () => {
      seedAccount('lecturer')
      const router = createAppRouter(createMemoryHistory())

      await router.push('/admin/statistics')
      await router.isReady()

      expect(router.currentRoute.value.name).toBe('forbidden')
    })

    it('guards the implemented course audit list by server permission', async () => {
      seedAccount('employee')
      const router = createAppRouter(createMemoryHistory())

      await router.push('/admin/course-audits')
      await router.isReady()

      expect(router.currentRoute.value.name).toBe('forbidden')
      expect(router.currentRoute.value.query.from).toBe('/admin/course-audits')
    })
  })
})
