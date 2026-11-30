import type { AxiosRequestConfig } from 'axios'
import MockAdapter from 'axios-mock-adapter'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  changePassword,
  clearAuthMemory,
  fetchCsrfToken,
  getSessionExpiresAt,
  login,
  toUserSummary,
} from '@/api/auth/auth'
import type { AuthUserData } from '@/api/auth/types'
import { DEFAULT_HOME_PATH } from '@/api/auth/redirect'
import { ApiError, apiClient, setCsrfToken } from '@/api/client'
import { useUserStore } from '@/stores/user'
import type { UserSummary } from '@/stores/user'

const mock = new MockAdapter(apiClient)

const CSRF_URL = '/auth/csrf'
const LOGIN_URL = '/auth/login'
const PASSWORD_URL = '/users/me/password'

const backendUser: AuthUserData = {
  id: '3f2a9c1e-5b7d-4e8a-9c2f-1d6b8a4e7f01',
  username: 'employee',
  displayName: '示例员工',
  status: 'ENABLED',
  roles: [
    { code: 'employee', name: '员工' },
    { code: 'lecturer', name: '讲师' },
  ],
  permissions: ['profile:self', 'course:learn', 'course:manage:own'],
  mustChangePassword: false,
  version: 2,
}

function envelope<T>(data: T) {
  return { code: 'OK', message: 'success', data, requestId: 'req_test_1' }
}

function loginPayload(overrides: Partial<AuthUserData> = {}) {
  return {
    user: { ...backendUser, ...overrides },
    csrfToken: 'session-token',
    sessionExpiresAt: '2026-11-26T10:00:00Z',
    homePath: '/lecturer/dashboard',
  }
}

function seededSummary(overrides: Partial<UserSummary> = {}): UserSummary {
  return {
    id: backendUser.id,
    username: backendUser.username,
    displayName: backendUser.displayName,
    roles: backendUser.roles.map((role) => ({ ...role })),
    permissions: [...backendUser.permissions],
    mustChangePassword: true,
    version: backendUser.version,
    homePath: '/employee/dashboard',
    ...overrides,
  }
}

function requests(url: string): AxiosRequestConfig[] {
  return mock.history.filter((entry) => typeof entry.url === 'string' && entry.url.endsWith(url))
}

function csrfHeader(config: AxiosRequestConfig | undefined): string | undefined {
  const headers = config?.headers as Record<string, unknown> | undefined
  const direct = headers?.['X-CSRF-Token'] ?? headers?.['x-csrf-token']
  if (typeof direct === 'string') return direct
  const getter = headers?.get
  if (typeof getter === 'function') {
    const value = (getter as (name: string) => unknown).call(headers, 'X-CSRF-Token')
    return typeof value === 'string' ? value : undefined
  }
  return undefined
}

function body(config: AxiosRequestConfig | undefined): Record<string, unknown> {
  const data = config?.data
  if (typeof data === 'string') return JSON.parse(data) as Record<string, unknown>
  if (data && typeof data === 'object') return data as Record<string, unknown>
  return {}
}

const storedWriters: { setItem: ReturnType<typeof vi.fn> } = { setItem: vi.fn() }

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  clearAuthMemory()
  setActivePinia(createPinia())
  storedWriters.setItem = vi.fn()
  vi.stubGlobal('localStorage', { setItem: storedWriters.setItem })
  vi.stubGlobal('sessionStorage', { setItem: storedWriters.setItem })
})

afterEach(() => {
  vi.unstubAllGlobals()
  clearAuthMemory()
})

describe('GET /auth/csrf', () => {
  it('keeps the pre-login token in memory only', async () => {
    mock.onGet(CSRF_URL).reply(200, envelope({ csrfToken: 'pre-login-token', expiresAt: '2026-11-26T08:15:00Z' }))
    const userStore = useUserStore()

    const data = await fetchCsrfToken(userStore)

    expect(data.csrfToken).toBe('pre-login-token')
    // 预登录阶段还没有会话，只同步内存令牌，不能凭空写入用户状态。
    expect(userStore.user).toBeNull()
    expect(userStore.csrfToken).toBe('pre-login-token')
    expect(storedWriters.setItem).not.toHaveBeenCalled()
    expect(requests(CSRF_URL)[0]?.url).toBe(CSRF_URL)
    expect(requests(CSRF_URL)[0]?.url).not.toContain('pre-login-token')
  })

  it('updates both the API client and the existing session in memory', async () => {
    mock.onGet(CSRF_URL).reply(200, envelope({ csrfToken: 'rotated-token', expiresAt: '2026-11-26T08:15:00Z' }))
    const userStore = useUserStore()
    userStore.setSession({ user: seededSummary(), csrfToken: 'old-token' })

    await fetchCsrfToken(userStore)

    expect(userStore.csrfToken).toBe('rotated-token')
    mock.onPost('/write-echo').reply(200, { code: 'OK' })
    await apiClient.post('/write-echo', { value: 1 })
    expect(csrfHeader(requests('/write-echo').at(-1))).toBe('rotated-token')
    expect(storedWriters.setItem).not.toHaveBeenCalled()
  })

  it('coalesces concurrent pre-login token requests into one HTTP call', async () => {
    let release: (value: [number, unknown]) => void = () => undefined
    mock.onGet(CSRF_URL).reply(
      () =>
        new Promise<[number, unknown]>((resolve) => {
          release = resolve
        }),
    )
    const userStore = useUserStore()

    const first = fetchCsrfToken(userStore)
    const second = fetchCsrfToken(userStore)
    await vi.waitFor(() => expect(requests(CSRF_URL)).toHaveLength(1))

    release([200, envelope({ csrfToken: 'shared-token', expiresAt: '2026-11-26T08:15:00Z' })])
    const [firstData, secondData] = await Promise.all([first, second])

    expect(firstData.csrfToken).toBe('shared-token')
    expect(secondData.csrfToken).toBe('shared-token')
    expect(userStore.csrfToken).toBe('shared-token')
    expect(requests(CSRF_URL)).toHaveLength(1)
  })

  it('does not let a delayed pre-login token overwrite a newly established session', async () => {
    let release: (value: [number, unknown]) => void = () => undefined
    mock.onGet(CSRF_URL).reply(
      () =>
        new Promise<[number, unknown]>((resolve) => {
          release = resolve
        }),
    )
    mock.onPost(LOGIN_URL).reply(200, envelope(loginPayload()))
    const userStore = useUserStore()

    const pendingToken = fetchCsrfToken(userStore)
    const pendingAssertion = expect(pendingToken).rejects.toBeDefined()
    await login({ username: 'employee', password: 'Passw0rd!' }, userStore)
    release([200, envelope({ csrfToken: 'stale-pre-login-token', expiresAt: '2026-11-26T08:15:00Z' })])
    await pendingAssertion

    expect(userStore.isAuthenticated).toBe(true)
    expect(userStore.csrfToken).toBe('session-token')
    mock.onPost('/write-echo').reply(200, { code: 'OK' })
    await apiClient.post('/write-echo', { value: 1 })
    expect(csrfHeader(requests('/write-echo').at(-1))).toBe('session-token')
  })

  it('fails with a stable code when the response carries no token', async () => {
    mock.onGet(CSRF_URL).reply(200, envelope({ csrfToken: '', expiresAt: '2026-11-26T08:15:00Z' }))
    const userStore = useUserStore()

    await expect(fetchCsrfToken(userStore)).rejects.toMatchObject<ApiError>({ code: 'CSRF_TOKEN_MISSING' })
    expect(userStore.user).toBeNull()
  })
})

describe('POST /auth/login', () => {
  it('sends the pre-login token as X-CSRF-Token and installs the returned session', async () => {
    mock.onGet(CSRF_URL).reply(200, envelope({ csrfToken: 'pre-login-token', expiresAt: '2026-11-26T08:15:00Z' }))
    mock.onPost(LOGIN_URL).reply(200, envelope(loginPayload()))
    const userStore = useUserStore()
    await fetchCsrfToken(userStore)

    const result = await login({ username: ' lecturer ', password: 'Passw0rd!' }, userStore)

    const loginRequest = requests(LOGIN_URL)[0]
    expect(csrfHeader(loginRequest)).toBe('pre-login-token')
    expect(body(loginRequest)).toEqual({ username: 'lecturer', password: 'Passw0rd!' })
    expect(loginRequest?.url).toBe(LOGIN_URL)

    expect(result.homePath).toBe('/lecturer/dashboard')
    expect(result.mustChangePassword).toBe(false)
    expect(result.sessionExpiresAt).toBe('2026-11-26T10:00:00Z')
    expect(getSessionExpiresAt()).toBe('2026-11-26T10:00:00Z')
    expect(userStore.csrfToken).toBe('session-token')
    expect(userStore.isAuthenticated).toBe(true)
    expect(userStore.user?.roles).toEqual(backendUser.roles)
    expect(userStore.user?.permissions).toEqual(backendUser.permissions)
    expect(userStore.user?.version).toBe(2)
    expect(userStore.user?.homePath).toBe('/lecturer/dashboard')

    mock.onPost('/write-echo').reply(200, { code: 'OK' })
    await apiClient.post('/write-echo', { value: 1 })
    expect(csrfHeader(requests('/write-echo').at(-1))).toBe('session-token')

    expect(storedWriters.setItem).not.toHaveBeenCalled()
    expect(requests(LOGIN_URL)[0]?.url).not.toContain('Passw0rd!')
    expect(requests(LOGIN_URL)[0]?.params).toBeUndefined()
  })

  it('does not install a login response after the session was cleared while the request was pending', async () => {
    let release: (value: [number, unknown]) => void = () => undefined
    mock.onPost(LOGIN_URL).reply(
      () =>
        new Promise<[number, unknown]>((resolve) => {
          release = resolve
        }),
    )
    const userStore = useUserStore()

    const pendingLogin = login({ username: 'employee', password: 'Passw0rd!' }, userStore)
    const pendingAssertion = expect(pendingLogin).rejects.toMatchObject<ApiError>({
      code: 'SESSION_SUPERSEDED',
    })
    await vi.waitFor(() => expect(requests(LOGIN_URL)).toHaveLength(1))
    userStore.clearSession()
    release([200, envelope(loginPayload())])
    await pendingAssertion

    expect(userStore.isAuthenticated).toBe(false)
    expect(userStore.csrfToken).toBe('')
  })

  it('keeps the forced password change flag from the server', async () => {
    mock.onPost(LOGIN_URL).reply(200, envelope(loginPayload({ mustChangePassword: true })))
    const userStore = useUserStore()

    const result = await login({ username: 'employee', password: 'Passw0rd!' }, userStore)

    expect(result.mustChangePassword).toBe(true)
    expect(userStore.mustChangePassword).toBe(true)
    expect(userStore.user?.homePath).toBe('/lecturer/dashboard')
  })

  it('rejects an unusable server home path and falls back to the default workbench', async () => {
    const payload = { ...loginPayload(), homePath: 'https://evil.example' }
    mock.onPost(LOGIN_URL).reply(200, envelope(payload))

    const result = await login({ username: 'employee', password: 'Passw0rd!' })

    expect(result.homePath).toBe(DEFAULT_HOME_PATH)
  })

  it('does not create a session or replay the request when CSRF validation fails', async () => {
    mock.onPost(LOGIN_URL).reply(403, {
      code: 'CSRF_TOKEN_INVALID',
      message: 'CSRF token is invalid or expired',
      requestId: 'req_test_2',
    })
    const userStore = useUserStore()

    await expect(login({ username: 'employee', password: 'Passw0rd!' }, userStore)).rejects.toMatchObject<ApiError>({
      code: 'CSRF_TOKEN_INVALID',
    })

    expect(requests(LOGIN_URL)).toHaveLength(1)
    expect(userStore.isAuthenticated).toBe(false)
    expect(userStore.csrfToken).toBe('')
  })

  it('surfaces credential and disabled errors unchanged for the form layer', async () => {
    mock.onPost(LOGIN_URL).reply(401, { code: 'INVALID_CREDENTIALS', message: 'Invalid username or password' })
    await expect(login({ username: 'employee', password: 'wrong' })).rejects.toMatchObject<ApiError>({
      code: 'INVALID_CREDENTIALS',
    })

    mock.onPost(LOGIN_URL).reply(403, { code: 'ACCOUNT_DISABLED', message: 'Account is disabled' })
    await expect(login({ username: 'employee', password: 'Passw0rd!' })).rejects.toMatchObject<ApiError>({
      code: 'ACCOUNT_DISABLED',
    })

    mock.onPost(LOGIN_URL).reply(429, { code: 'RATE_LIMITED', message: 'Too many login attempts' })
    await expect(login({ username: 'employee', password: 'Passw0rd!' })).rejects.toMatchObject<ApiError>({
      code: 'RATE_LIMITED',
    })

    expect(requests(LOGIN_URL)).toHaveLength(3)
  })

  it('keeps the pre-login CSRF token after invalid credentials so the form can retry', async () => {
    setCsrfToken('pre-login-token')
    mock.onPost(LOGIN_URL).reply(401, { code: 'INVALID_CREDENTIALS', message: 'Invalid username or password' })

    await expect(login({ username: 'employee', password: 'wrong' })).rejects.toMatchObject<ApiError>({
      code: 'INVALID_CREDENTIALS',
    })

    mock.onPost('/write-echo').reply(200, { code: 'OK' })
    await apiClient.post('/write-echo', { value: 1 })
    expect(csrfHeader(requests('/write-echo').at(-1))).toBe('pre-login-token')
    expect(useUserStore().isAuthenticated).toBe(false)
    expect(storedWriters.setItem).not.toHaveBeenCalled()
  })
})

describe('POST /users/me/password', () => {
  it('rotates the in-memory token and clears the forced change flag', async () => {
    setCsrfToken('session-token')
    const userStore = useUserStore()
    userStore.setSession({ user: seededSummary(), csrfToken: 'session-token' })
    mock.onPost(PASSWORD_URL).reply(
      200,
      envelope({ csrfToken: 'rotated-token', sessionExpiresAt: '2026-11-26T12:00:00Z', mustChangePassword: false }),
    )

    const result = await changePassword({ currentPassword: 'Passw0rd!', newPassword: 'NewPassw0rd' }, userStore)

    const passwordRequest = requests(PASSWORD_URL)[0]
    expect(csrfHeader(passwordRequest)).toBe('session-token')
    expect(body(passwordRequest)).toEqual({ currentPassword: 'Passw0rd!', newPassword: 'NewPassw0rd' })

    expect(userStore.csrfToken).toBe('rotated-token')
    expect(userStore.mustChangePassword).toBe(false)
    expect(userStore.user?.username).toBe('employee')
    expect(userStore.user?.version).toBe(2)
    expect(result.mustChangePassword).toBe(false)
    expect(result.homePath).toBe('/employee/dashboard')
    expect(result.sessionExpiresAt).toBe('2026-11-26T12:00:00Z')
    expect(getSessionExpiresAt()).toBe('2026-11-26T12:00:00Z')
    expect(storedWriters.setItem).not.toHaveBeenCalled()
    expect(requests(PASSWORD_URL)[0]?.url).not.toContain('NewPassw0rd')
    expect(requests(PASSWORD_URL)[0]?.params).toBeUndefined()
  })

  it('honours a server response that still requires a password change', async () => {
    const userStore = useUserStore()
    userStore.setSession({ user: seededSummary(), csrfToken: 'session-token' })
    mock.onPost(PASSWORD_URL).reply(
      200,
      envelope({ csrfToken: 'rotated-token', sessionExpiresAt: '2026-11-26T12:00:00Z', mustChangePassword: true }),
    )

    const result = await changePassword({ currentPassword: 'Passw0rd!', newPassword: 'NewPassw0rd' }, userStore)

    expect(result.mustChangePassword).toBe(true)
    expect(userStore.mustChangePassword).toBe(true)
  })

  it('reports the server validation field when the current password is wrong', async () => {
    const userStore = useUserStore()
    userStore.setSession({ user: seededSummary(), csrfToken: 'session-token' })
    mock.onPost(PASSWORD_URL).reply(400, {
      code: 'VALIDATION_ERROR',
      message: 'Current password is incorrect',
      errors: [{ field: 'currentPassword', message: 'Current password is incorrect' }],
    })

    await expect(
      changePassword({ currentPassword: 'wrong', newPassword: 'NewPassw0rd' }, userStore),
    ).rejects.toMatchObject<ApiError>({ code: 'VALIDATION_ERROR' })

    expect(userStore.user?.mustChangePassword).toBe(true)
    expect(requests(PASSWORD_URL)).toHaveLength(1)
  })

  it('keeps the session untouched when no session has been restored', async () => {
    setCsrfToken('session-token')
    mock.onPost(PASSWORD_URL).reply(
      200,
      envelope({ csrfToken: 'rotated-token', sessionExpiresAt: '2026-11-26T12:00:00Z', mustChangePassword: false }),
    )

    const result = await changePassword({ currentPassword: 'Passw0rd!', newPassword: 'NewPassw0rd' })

    expect(result.homePath).toBe(DEFAULT_HOME_PATH)
    expect(getSessionExpiresAt()).toBe('2026-11-26T12:00:00Z')
  })
})

describe('authentication memory lifecycle', () => {
  it('clears the client token and expiry on logout-style reset', async () => {
    setCsrfToken('session-token')
    mock.onPost('/write-echo').reply(200, { code: 'OK' })

    clearAuthMemory()
    await apiClient.post('/write-echo', { value: 1 })

    expect(csrfHeader(requests('/write-echo').at(-1))).toBeUndefined()
    expect(getSessionExpiresAt()).toBe('')
  })

  it('maps the backend user model onto the store summary', () => {
    const summary = toUserSummary(backendUser, '/employee/dashboard')

    expect(summary).toEqual({
      id: backendUser.id,
      username: 'employee',
      displayName: '示例员工',
      roles: backendUser.roles,
      permissions: backendUser.permissions,
      mustChangePassword: false,
      version: 2,
      homePath: '/employee/dashboard',
    })
    expect(toUserSummary(backendUser, '//evil.example').homePath).toBe(DEFAULT_HOME_PATH)
    expect(toUserSummary(backendUser, '').homePath).toBe(DEFAULT_HOME_PATH)
  })
})
