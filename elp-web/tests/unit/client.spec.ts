import MockAdapter from 'axios-mock-adapter'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  ApiError,
  apiClient,
  buildLoginRedirectPath,
  clearCsrfToken,
  setCsrfToken,
} from '@/api/client'
import { useUserStore } from '@/stores/user'
import type { UserSummary } from '@/stores/user'

const mock = new MockAdapter(apiClient)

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

function stubBrowser(currentPath: string) {
  const url = new URL(currentPath, 'http://elp.local')
  const replace = vi.fn()
  const sessionStorage = new MemoryStorage()
  const localStorage = new MemoryStorage()
  vi.stubGlobal('window', {
    location: {
      pathname: url.pathname,
      search: url.search,
      hash: url.hash,
      replace,
    },
    sessionStorage,
    localStorage,
  })
  return { replace, sessionStorage, localStorage }
}

function seedSession() {
  const user: UserSummary = {
    id: 'user-1',
    username: 'employee',
    displayName: '示例员工',
    roles: [{ code: 'employee', name: '员工' }],
    permissions: ['course:learn'],
    mustChangePassword: false,
    version: 1,
    homePath: '/employee/dashboard',
  }
  const userStore = useUserStore()
  userStore.setSession({
    user,
    csrfToken: 'session-token',
    sessionExpiresAt: '2026-11-27T10:00:00Z',
  })
  return userStore
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  clearCsrfToken()
  setActivePinia(createPinia())
})

afterEach(() => {
  mock.reset()
  clearCsrfToken()
  vi.unstubAllGlobals()
})

describe('API client scaffold', () => {
  it('attaches the in-memory CSRF token to write requests', async () => {
    const setItem = vi.fn()
    vi.stubGlobal('localStorage', { setItem })
    vi.stubGlobal('sessionStorage', { setItem })
    mock.onPost('/example').reply(200, { ok: true })
    setCsrfToken('memory-token')

    await apiClient.post('/example', { value: 1 })

    expect(mock.history.post[0]?.headers?.['X-CSRF-Token']).toBe('memory-token')
    expect(setItem).not.toHaveBeenCalled()
  })

  it('normalizes backend error envelopes', async () => {
    mock.onGet('/failure').reply(403, {
      code: 'FORBIDDEN',
      message: '无权访问',
      data: null,
      requestId: 'request-1',
    })

    await expect(apiClient.get('/failure')).rejects.toMatchObject<ApiError>({
      name: 'ApiError',
      code: 'FORBIDDEN',
      message: '无权访问',
      requestId: 'request-1',
      status: 403,
    })
  })

  it.each([
    [500, 'INTERNAL_ERROR'],
    [503, 'SERVICE_UNAVAILABLE'],
    [429, 'RATE_LIMITED'],
  ])('preserves structured HTTP %s failures without treating them as session expiry', async (status, code) => {
    const { replace, sessionStorage } = stubBrowser('/employee/dashboard')
    sessionStorage.setItem('elp:learning:sessionKey', 'active-session')
    const userStore = seedSession()
    setCsrfToken('session-token')
    mock.onGet('/temporary-failure').reply(status, {
      code,
      message: 'temporary failure',
      requestId: `request-${status}`,
    })

    await expect(apiClient.get('/temporary-failure')).rejects.toMatchObject<ApiError>({
      code,
      status,
    })

    expect(userStore.isAuthenticated).toBe(true)
    expect(userStore.csrfToken).toBe('session-token')
    expect(sessionStorage.getItem('elp:learning:sessionKey')).toBe('active-session')
    expect(replace).not.toHaveBeenCalled()
  })
})

describe('unified 401 session expiry', () => {
  it('clears memory and user-scoped storage, then replaces the document with a safe login redirect', async () => {
    const { replace, sessionStorage, localStorage } = stubBrowser('/courses/course-1/learn?position=120#video')
    sessionStorage.setItem('elp:learning:sessionKey', 'old-session')
    sessionStorage.setItem('elp:progress:pending:user-1', 'old-event')
    sessionStorage.setItem('other-app:keep', 'keep')
    localStorage.setItem('elp:learning:sessionKey', 'old-local-session')
    localStorage.setItem('elp:progress:pending:user-1', 'old-local-event')
    localStorage.setItem('other-app:keep', 'keep')
    const userStore = seedSession()
    setCsrfToken('session-token')
    mock.onGet('/expired').reply(401, {
      code: 'UNAUTHENTICATED',
      message: '登录状态已失效',
      data: null,
      requestId: 'request-expired',
    })
    mock.onPost('/write-echo').reply(200, { ok: true })

    await expect(apiClient.get('/expired')).rejects.toMatchObject<ApiError>({ code: 'UNAUTHENTICATED' })

    expect(userStore.user).toBeNull()
    expect(userStore.csrfToken).toBe('')
    expect(userStore.sessionExpiresAt).toBe('')
    expect(userStore.sessionRestored).toBe(false)
    expect(sessionStorage.getItem('elp:learning:sessionKey')).toBeNull()
    expect(sessionStorage.getItem('elp:progress:pending:user-1')).toBeNull()
    expect(localStorage.getItem('elp:learning:sessionKey')).toBeNull()
    expect(localStorage.getItem('elp:progress:pending:user-1')).toBeNull()
    expect(sessionStorage.getItem('other-app:keep')).toBe('keep')
    expect(localStorage.getItem('other-app:keep')).toBe('keep')
    expect(replace).toHaveBeenCalledTimes(1)
    expect(replace).toHaveBeenCalledWith(
      '/login?redirect=%2Fcourses%2Fcourse-1%2Flearn%3Fposition%3D120%23video',
    )

    await apiClient.post('/write-echo', { value: 1 })
    expect(mock.history.post[0]?.headers?.['X-CSRF-Token']).toBeUndefined()
  })

  it('handles a 401 without a backend envelope and falls back when the current target is unsafe', async () => {
    const { replace } = stubBrowser('/courses?next=https://evil.example/pawn')
    seedSession()
    setCsrfToken('session-token')
    mock.onGet('/expired').reply(401, 'Unauthorized')

    await expect(apiClient.get('/expired')).rejects.toMatchObject({ response: { status: 401 } })

    expect(useUserStore().isAuthenticated).toBe(false)
    expect(replace).toHaveBeenCalledWith('/login?redirect=%2Femployee%2Fdashboard')
  })

  it('does not navigate in a loop when a 401 occurs on the login page', async () => {
    const { replace } = stubBrowser('/login?redirect=%2Fcourses')
    seedSession()
    setCsrfToken('session-token')
    mock.onGet('/expired').reply(401, { code: 'UNAUTHENTICATED', message: '登录状态已失效' })

    await expect(apiClient.get('/expired')).rejects.toMatchObject<ApiError>({ code: 'UNAUTHENTICATED' })

    expect(useUserStore().isAuthenticated).toBe(false)
    expect(replace).not.toHaveBeenCalled()
  })

  it('keeps login credential failures on the form without clearing the pre-login token or navigating', async () => {
    const { replace, sessionStorage } = stubBrowser('/login')
    sessionStorage.setItem('other-app:keep', 'keep')
    setCsrfToken('pre-login-token')
    mock.onPost('/auth/login').reply(401, {
      code: 'INVALID_CREDENTIALS',
      message: '账号或密码错误',
    })
    mock.onPost('/write-echo').reply(200, { ok: true })

    await expect(apiClient.post('/auth/login', { username: 'employee', password: 'wrong' }))
      .rejects.toMatchObject<ApiError>({ code: 'INVALID_CREDENTIALS' })

    expect(replace).not.toHaveBeenCalled()
    expect(sessionStorage.getItem('other-app:keep')).toBe('keep')
    await apiClient.post('/write-echo', { value: 1 })
    expect(mock.history.post[1]?.headers?.['X-CSRF-Token']).toBe('pre-login-token')
  })

  it('leaves CSRF 403 handling to the existing business flow', async () => {
    const { replace, sessionStorage } = stubBrowser('/employee/dashboard')
    sessionStorage.setItem('elp:learning:sessionKey', 'active-session')
    const userStore = seedSession()
    setCsrfToken('session-token')
    mock.onPost('/write').reply(403, {
      code: 'CSRF_TOKEN_INVALID',
      message: '安全校验已过期',
    })
    mock.onPost('/write-echo').reply(200, { ok: true })

    await expect(apiClient.post('/write', { value: 1 }))
      .rejects.toMatchObject<ApiError>({ code: 'CSRF_TOKEN_INVALID' })

    expect(userStore.isAuthenticated).toBe(true)
    expect(sessionStorage.getItem('elp:learning:sessionKey')).toBe('active-session')
    expect(replace).not.toHaveBeenCalled()
    await apiClient.post('/write-echo', { value: 1 })
    expect(mock.history.post[1]?.headers?.['X-CSRF-Token']).toBe('session-token')
  })

  it('continues cleanup and redirect when browser storage is unavailable', async () => {
    const replace = vi.fn()
    const unavailableStorage = {
      get length(): number {
        throw new Error('storage denied')
      },
    }
    vi.stubGlobal('window', {
      location: { pathname: '/profile', search: '', hash: '', replace },
      sessionStorage: unavailableStorage,
      localStorage: unavailableStorage,
    })
    seedSession()
    setCsrfToken('session-token')
    mock.onGet('/expired').reply(401, { code: 'UNAUTHENTICATED', message: '登录状态已失效' })

    await expect(apiClient.get('/expired')).rejects.toMatchObject<ApiError>({ code: 'UNAUTHENTICATED' })

    expect(useUserStore().isAuthenticated).toBe(false)
    expect(replace).toHaveBeenCalledWith('/login?redirect=%2Fprofile')
  })
})

describe('login redirect builder', () => {
  it('preserves safe internal query and hash targets', () => {
    expect(buildLoginRedirectPath('/courses?page=2#catalog')).toBe(
      '/login?redirect=%2Fcourses%3Fpage%3D2%23catalog',
    )
    expect(buildLoginRedirectPath('/change-password?redirect=%2Fprofile')).toBe(
      '/login?redirect=%2Fprofile',
    )
  })

  it.each([
    'https://evil.example/path',
    '//evil.example/path',
    '/\\evil.example',
    '/%2f%2fevil.example',
    '/x?url=https://evil.example',
  ])('rejects unsafe redirect target %s', (target) => {
    expect(buildLoginRedirectPath(target)).toBe('/login?redirect=%2Femployee%2Fdashboard')
  })

  it.each(['/login', '/login/', '/login?redirect=%2Fcourses'])('does not redirect the login page %s', (path) => {
    expect(buildLoginRedirectPath(path)).toBeNull()
  })
})
