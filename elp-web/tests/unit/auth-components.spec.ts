import type { AxiosRequestConfig } from 'axios'
import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createPinia, setActivePinia } from 'pinia'
import { createApp, h, type Component, type VNode } from 'vue'
import { createMemoryHistory } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { clearAuthMemory } from '@/api/auth/auth'
import { apiClient, clearCsrfToken, setCsrfToken } from '@/api/client'
import ChangePasswordForm from '@/components/auth/ChangePasswordForm.vue'
import LoginForm from '@/components/auth/LoginForm.vue'
import ChangePasswordView from '@/pages/ChangePasswordView.vue'
import LoginView from '@/pages/LoginView.vue'
import { createAppRouter } from '@/router'
import { useUserStore } from '@/stores/user'
import type { UserSummary } from '@/stores/user'

const mock = new MockAdapter(apiClient)

const CSRF_URL = '/auth/csrf'
const LOGIN_URL = '/auth/login'
const PASSWORD_URL = '/users/me/password'

const CSRF_OK = {
  code: 'OK',
  message: 'success',
  data: { csrfToken: 'pre-login-token', expiresAt: '2026-11-26T08:15:00Z' },
  requestId: 'req_test_csrf',
}

const LOGIN_OK = {
  code: 'OK',
  message: 'success',
  data: {
    user: {
      id: '3f2a9c1e-5b7d-4e8a-9c2f-1d6b8a4e7f01',
      username: 'employee',
      displayName: '示例员工',
      status: 'ENABLED',
      roles: [{ code: 'employee', name: '员工' }],
      permissions: ['profile:self', 'course:learn'],
      mustChangePassword: false,
      version: 1,
    },
    csrfToken: 'session-token',
    sessionExpiresAt: '2026-11-26T10:00:00Z',
    homePath: '/employee/dashboard',
  },
  requestId: 'req_test_login',
}

const PASSWORD_OK = {
  code: 'OK',
  message: 'success',
  data: { csrfToken: 'rotated-token', sessionExpiresAt: '2026-11-26T12:00:00Z', mustChangePassword: false },
  requestId: 'req_test_password',
}

function failure(code: string, message: string, field?: string) {
  return {
    code,
    message,
    data: null,
    errors: field ? [{ field, message }] : undefined,
    requestId: `req_test_${code.toLowerCase()}`,
  }
}

function seededSummary(overrides: Partial<UserSummary> = {}): UserSummary {
  return {
    id: '3f2a9c1e-5b7d-4e8a-9c2f-1d6b8a4e7f01',
    username: 'employee',
    displayName: '示例员工',
    roles: [{ code: 'employee', name: '员工' }],
    permissions: ['profile:self', 'course:learn'],
    mustChangePassword: true,
    version: 1,
    homePath: '/employee/dashboard',
    ...overrides,
  }
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null

function open(component: Component, props: Record<string, unknown> = {}): HTMLElement {
  host = document.createElement('div')
  document.body.appendChild(host)
  const pinia = createPinia()
  setActivePinia(pinia)
  app = createApp({ render: (): VNode => h(component, props) })
  app.use(pinia)
  app.use(ElementPlus)
  app.mount(host)
  return host
}

/** 模拟 P0-03B 的会话恢复：内存客户端令牌 + Store 会话状态。 */
function restoreSession(overrides: Partial<UserSummary> = {}): ReturnType<typeof useUserStore> {
  setCsrfToken('session-token')
  const userStore = useUserStore()
  userStore.setSession({ user: seededSummary(overrides), csrfToken: 'session-token' })
  return userStore
}

function element(id: string): HTMLElement | null {
  return host?.querySelector(`#${id}`) ?? null
}

function fill(id: string, value: string): void {
  const input = host?.querySelector<HTMLInputElement>(`#${id}`)
  if (!input) throw new Error(`missing input #${id}`)
  input.value = value
  input.dispatchEvent(new Event('input', { bubbles: true }))
}

function submit(): void {
  const form = host?.querySelector('form')
  if (!form) throw new Error('missing native form element')
  form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
}

function clickButton(selector: string): void {
  const button = host?.querySelector<HTMLButtonElement>(selector)
  if (!button) throw new Error(`missing button ${selector}`)
  button.click()
}

function text(): string {
  return host?.textContent ?? ''
}

function statusText(): string {
  return host?.querySelector('[role="status"][aria-live="polite"]')?.textContent ?? ''
}

function alertText(): string {
  return host?.querySelector('[role="alert"][aria-live="assertive"]')?.textContent ?? ''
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

function bodyOf(config: AxiosRequestConfig | undefined): Record<string, unknown> {
  const data = config?.data
  if (typeof data === 'string') return JSON.parse(data) as Record<string, unknown>
  if (data && typeof data === 'object') return data as Record<string, unknown>
  return {}
}

function calls(method: 'get' | 'post', url: string): AxiosRequestConfig[] {
  return mock.history[method].filter((entry) => entry.url === url)
}

/** Element Plus 会防抖错误文案，接口又是异步的，因此统一用轮询等待而不是 tick 计数。 */
async function until(check: () => boolean, describeState: () => string): Promise<void> {
  await vi.waitFor(
    () => {
      if (!check()) throw new Error(describeState())
    },
    { timeout: 2_000, interval: 20 },
  )
}

const waitStatus = (fragment: string) =>
  until(() => statusText().includes(fragment), () => `status: ${statusText()}`)

const waitAlert = (fragment: string) => until(() => alertText().includes(fragment), () => `alert: ${alertText()})`)

const waitCsrfCalls = (count: number) =>
  until(() => calls('get', CSRF_URL).length === count, () => `csrf calls: ${calls('get', CSRF_URL).length}`)

const settle = (ms = 150) => new Promise((resolve) => setTimeout(resolve, ms))

const fieldErrors = (): string[] =>
  [...(host?.querySelectorAll('.el-form-item__error[role="alert"]') ?? [])].map(
    (node) => node.textContent?.trim() ?? '',
  )

const waitFieldErrors = (count: number) =>
  until(() => fieldErrors().length === count, () => `field errors: ${JSON.stringify(fieldErrors())}`)

/** 只检查可交互元素，避免把“不提供注册/找回密码”这类说明文字误判为功能入口。 */
function interactiveLabels(root: HTMLElement): string {
  return [...root.querySelectorAll('a, button')]
    .map((node) => `${node.tagName}:${node.textContent?.trim() ?? ''}`)
    .join(' ')
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  clearAuthMemory()
  clearCsrfToken()
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  document.body.innerHTML = ''
})

describe('LoginForm', () => {
  it('fetches the pre-login token on mount and renders an accessible form without out-of-scope entries', async () => {
    mock.onGet(CSRF_URL).reply(200, CSRF_OK)
    const root = open(LoginForm)
    await waitCsrfCalls(1)

    expect(element('login-username')?.getAttribute('type')).toBe('text')
    expect(element('login-password')?.getAttribute('type')).toBe('password')

    const usernameLabel = root.querySelector('label[for="login-username"]')
    const passwordLabel = root.querySelector('label[for="login-password"]')
    expect(usernameLabel?.textContent).toContain('账号')
    expect(usernameLabel?.textContent).toContain('3～50')
    expect(passwordLabel?.textContent).toContain('密码')

    expect(root.querySelector('[role="status"][aria-live="polite"]')).not.toBeNull()
    const button = root.querySelector('button[type="submit"]')
    expect(button).not.toBeNull()
    expect(button?.hasAttribute('disabled')).toBe(false)
    expect(interactiveLabels(root)).not.toMatch(/注册|找回密码|忘记密码|第三方|角色|测验|AI 助手/)
  })

  it('shares a delayed first CSRF request between mount and login submission', async () => {
    let release: (value: [number, unknown]) => void = () => undefined
    mock.onGet(CSRF_URL).reply(
      () =>
        new Promise<[number, unknown]>((resolve) => {
          release = resolve
        }),
    )
    mock.onPost(LOGIN_URL).reply(200, LOGIN_OK)
    open(LoginForm)
    await vi.waitFor(() => expect(element('login-username')).not.toBeNull())

    fill('login-username', 'employee')
    fill('login-password', 'Passw0rd!')
    submit()
    await waitStatus('正在登录，请稍候')
    expect(calls('get', CSRF_URL)).toHaveLength(1)
    expect(calls('post', LOGIN_URL)).toHaveLength(0)

    release([200, CSRF_OK])
    await waitStatus('登录成功')
    expect(calls('get', CSRF_URL)).toHaveLength(1)
    expect(calls('post', LOGIN_URL)).toHaveLength(1)
  })

  it('aborts login when the required CSRF token cannot be fetched', async () => {
    mock.onGet(CSRF_URL).networkError()
    mock.onPost(LOGIN_URL).reply(200, LOGIN_OK)
    const onSuccess = vi.fn()
    open(LoginForm, { onSuccess })
    await waitAlert('网络连接异常')

    fill('login-username', 'employee')
    fill('login-password', 'Passw0rd!')
    submit()
    await waitCsrfCalls(2)
    await waitStatus('安全校验令牌获取失败')

    expect(calls('post', LOGIN_URL)).toHaveLength(0)
    expect(onSuccess).not.toHaveBeenCalled()
    expect(useUserStore().isAuthenticated).toBe(false)
  })

  it('toggles password visibility with a keyboard reachable pressed state', async () => {
    mock.onGet(CSRF_URL).reply(200, CSRF_OK)
    const root = open(LoginForm)
    await waitCsrfCalls(1)

    const toggle = root.querySelector<HTMLButtonElement>('.password-toggle')
    expect(toggle?.textContent?.trim()).toBe('显示密码')
    expect(toggle?.getAttribute('aria-pressed')).toBe('false')
    expect(toggle?.getAttribute('aria-controls')).toBe('login-password')
    expect(toggle?.tabIndex).toBeGreaterThanOrEqual(0)

    clickButton('.password-toggle')
    await until(
      () => element('login-password')?.getAttribute('type') === 'text',
      () => `type: ${element('login-password')?.getAttribute('type')}`,
    )
    expect(toggle?.getAttribute('aria-pressed')).toBe('true')
    expect(toggle?.textContent?.trim()).toBe('隐藏密码')
  })

  it('blocks submit until the input passes validation and never calls the login API', async () => {
    mock.onGet(CSRF_URL).reply(200, CSRF_OK)
    const root = open(LoginForm)
    await waitCsrfCalls(1)

    submit()
    await waitFieldErrors(2)

    expect(calls('post', LOGIN_URL)).toHaveLength(0)
    expect(statusText()).toContain('请先修正表单中的错误')
    expect(fieldErrors()).toEqual(['请输入账号。', '请输入密码。'])
    expect(useUserStore().isAuthenticated).toBe(false)
  })

  it('submits once with the in-memory token and reports the rotation to the page', async () => {
    mock.onGet(CSRF_URL).reply(200, CSRF_OK)
    mock.onPost(LOGIN_URL).reply(200, LOGIN_OK)
    const onSuccess = vi.fn()
    open(LoginForm, { onSuccess })
    await waitCsrfCalls(1)

    fill('login-username', 'employee')
    fill('login-password', 'Passw0rd!')
    submit()
    await waitStatus('登录成功')

    const request = calls('post', LOGIN_URL)[0]
    expect(headerOf(request, 'X-CSRF-Token')).toBe('pre-login-token')
    expect(bodyOf(request)).toEqual({ username: 'employee', password: 'Passw0rd!' })
    expect(request?.url).toBe(LOGIN_URL)
    expect(calls('post', LOGIN_URL)).toHaveLength(1)
    expect(onSuccess).toHaveBeenCalledTimes(1)
    expect(onSuccess.mock.calls[0]?.[0]).toMatchObject({ homePath: '/employee/dashboard', mustChangePassword: false })

    const userStore = useUserStore()
    expect(userStore.csrfToken).toBe('session-token')
    expect(userStore.user?.username).toBe('employee')
  })

  it('shows the credential failure without replaying the login request', async () => {
    mock.onGet(CSRF_URL).reply(200, CSRF_OK)
    mock.onPost(LOGIN_URL).reply(401, failure('INVALID_CREDENTIALS', 'Invalid username or password'))
    const onSuccess = vi.fn()
    open(LoginForm, { onSuccess })
    await waitCsrfCalls(1)

    fill('login-username', 'employee')
    fill('login-password', 'WrongPass1')
    submit()
    await waitAlert('INVALID_CREDENTIALS')

    expect(calls('post', LOGIN_URL)).toHaveLength(1)
    expect(onSuccess).not.toHaveBeenCalled()
    expect(alertText()).toContain('账号或密码错误')
    expect(text()).not.toContain('Invalid username or password')
    expect(statusText()).toContain('登录失败')
  })

  it('refreshes the in-memory token after a CSRF rejection and waits for the user to resubmit', async () => {
    mock.onGet(CSRF_URL).reply(200, CSRF_OK)
    mock.onPost(LOGIN_URL).reply(403, failure('CSRF_TOKEN_INVALID', 'CSRF token is invalid or expired'))
    open(LoginForm)
    await waitCsrfCalls(1)

    fill('login-username', 'employee')
    fill('login-password', 'Passw0rd!')
    submit()
    await waitAlert('CSRF_TOKEN_INVALID')
    await waitCsrfCalls(3)

    expect(calls('post', LOGIN_URL)).toHaveLength(1)
    expect(statusText()).toContain('重新提交登录')
    expect(useUserStore().isAuthenticated).toBe(false)
  })

  it('keeps the submit button busy so a double click cannot replay the write', async () => {
    mock.onGet(CSRF_URL).reply(200, CSRF_OK)
    let release: (value: [number, unknown]) => void = () => undefined
    mock.onPost(LOGIN_URL).reply(
      () =>
        new Promise<[number, unknown]>((resolve) => {
          release = resolve
        }),
    )
    const root = open(LoginForm)
    await waitCsrfCalls(1)

    fill('login-username', 'employee')
    fill('login-password', 'Passw0rd!')
    submit()
    await waitStatus('正在登录，请稍候')

    const button = root.querySelector<HTMLButtonElement>('button[type="submit"]')
    expect(button?.disabled).toBe(true)
    button?.click()
    submit()
    expect(calls('post', LOGIN_URL)).toHaveLength(1)

    release([200, LOGIN_OK])
    await waitStatus('登录成功')
    expect(calls('post', LOGIN_URL)).toHaveLength(1)
  })

  it('reports a disabled account', async () => {
    mock.onGet(CSRF_URL).reply(200, CSRF_OK)
    mock.onPost(LOGIN_URL).reply(403, failure('ACCOUNT_DISABLED', 'Account is disabled'))
    open(LoginForm)
    await waitCsrfCalls(1)

    fill('login-username', 'employee')
    fill('login-password', 'Passw0rd!')
    submit()
    await waitAlert('该账号已停用')

    expect(alertText()).toContain('ACCOUNT_DISABLED')
    expect(useUserStore().isAuthenticated).toBe(false)
  })

  it('reports a rate limited login and keeps the fields editable', async () => {
    mock.onGet(CSRF_URL).reply(200, CSRF_OK)
    mock.onPost(LOGIN_URL).reply(429, failure('RATE_LIMITED', 'Too many login attempts'))
    const root = open(LoginForm)
    await waitCsrfCalls(1)

    fill('login-username', 'employee')
    fill('login-password', 'Passw0rd!')
    submit()
    await waitAlert('操作过于频繁')

    const button = root.querySelector<HTMLButtonElement>('button[type="submit"]')
    expect(button?.disabled).toBe(false)
    expect(root.querySelector('#login-username')?.hasAttribute('disabled')).toBe(false)
    expect(calls('post', LOGIN_URL)).toHaveLength(1)
  })

  it('reports a transport failure without exposing the backend body', async () => {
    mock.onGet(CSRF_URL).reply(500, 'Traceback: internal traceback at /app/main.py')
    open(LoginForm)
    await waitAlert('操作未能完成')

    expect(alertText()).toContain('HTTP_500')
    expect(text()).not.toContain('/app/main.py')
    expect(text()).not.toContain('Traceback')
  })

  it('renders a native form submit button so the keyboard can submit the form', async () => {
    mock.onGet(CSRF_URL).reply(200, CSRF_OK)
    const root = open(LoginForm)
    await waitCsrfCalls(1)

    const form = root.querySelector('form')
    const button = root.querySelector<HTMLButtonElement>('button[type="submit"]')
    expect(form).not.toBeNull()
    expect(button?.getAttribute('type')).toBe('submit')
    expect(form?.contains(button)).toBe(true)
    expect(root.querySelector('input[name="username"]')?.getAttribute('autocomplete')).toBe('username')
    expect(root.querySelector('input[name="password"]')?.getAttribute('autocomplete')).toBe('current-password')
    expect(calls('post', LOGIN_URL)).toHaveLength(0)
  })
})

describe('ChangePasswordForm', () => {
  it('renders the forced change copy with three labelled password fields', async () => {
    const root = open(ChangePasswordForm, { forced: true })
    await settle()

    expect(root.querySelector('h2')?.textContent).toContain('首次登录：修改初始密码')
    expect(root.querySelector('label[for="change-current-password"]')?.textContent).toContain('当前密码')
    expect(root.querySelector('label[for="change-new-password"]')?.textContent).toContain('8～64')
    expect(root.querySelector('label[for="change-confirm-password"]')?.textContent).toContain('确认新密码')
    expect(root.querySelectorAll('input[type="password"]')).toHaveLength(3)
    expect(root.querySelectorAll('input[type="text"]')).toHaveLength(0)
    expect(root.querySelector('.password-toggle')).toBeNull()
    expect(statusText()).toContain('首次登录必须先修改初始密码')
    expect(interactiveLabels(root)).not.toMatch(/注册|找回密码|第三方|角色|测验|AI 助手/)
  })

  it('validates the password policy locally before calling the API', async () => {
    open(ChangePasswordForm, { forced: true })
    restoreSession()
    await settle()

    fill('change-current-password', 'OldPass123')
    fill('change-new-password', 'abcdefgh')
    fill('change-confirm-password', 'abcdefg1')
    submit()
    await waitFieldErrors(2)

    expect(calls('post', PASSWORD_URL)).toHaveLength(0)
    expect(fieldErrors()).toEqual(['新密码必须包含至少一个数字。', '两次输入的新密码不一致。'])
    expect(statusText()).toContain('请先修正表单中的错误')

    fill('change-new-password', 'NewPass123')
    fill('change-confirm-password', 'NewPass123')
    await waitFieldErrors(0)
  })

  it('rotates the in-memory token, clears the forced flag and reports success', async () => {
    mock.onPost(PASSWORD_URL).reply(200, PASSWORD_OK)
    const onSuccess = vi.fn()
    open(ChangePasswordForm, { onSuccess })
    const userStore = restoreSession()
    await settle()
    expect(userStore.mustChangePassword).toBe(true)

    fill('change-current-password', 'Passw0rd!')
    fill('change-new-password', 'NewPass123')
    fill('change-confirm-password', 'NewPass123')
    submit()
    await waitStatus('密码修改成功')

    const request = calls('post', PASSWORD_URL)[0]
    expect(headerOf(request, 'X-CSRF-Token')).toBe('session-token')
    expect(bodyOf(request)).toEqual({ currentPassword: 'Passw0rd!', newPassword: 'NewPass123' })
    expect(calls('post', PASSWORD_URL)).toHaveLength(1)
    expect(onSuccess).toHaveBeenCalledTimes(1)
    expect(onSuccess.mock.calls[0]?.[0]).toMatchObject({ mustChangePassword: false, homePath: '/employee/dashboard' })
    expect(userStore.csrfToken).toBe('rotated-token')
    expect(userStore.mustChangePassword).toBe(false)
    expect(userStore.user?.version).toBe(1)
    expect((element('change-new-password') as HTMLInputElement | null)?.value).toBe('')
    expect((element('change-confirm-password') as HTMLInputElement | null)?.value).toBe('')
  })

  it('marks the wrong current password and keeps the forced flag', async () => {
    mock.onPost(PASSWORD_URL).reply(
      400,
      failure('VALIDATION_ERROR', 'Current password is incorrect', 'currentPassword'),
    )
    const onSuccess = vi.fn()
    open(ChangePasswordForm, { onSuccess })
    const userStore = restoreSession()
    await settle()

    fill('change-current-password', 'WrongPass1')
    fill('change-new-password', 'NewPass123')
    fill('change-confirm-password', 'NewPass123')
    submit()
    await waitAlert('VALIDATION_ERROR')
    await waitFieldErrors(1)

    expect(calls('post', PASSWORD_URL)).toHaveLength(1)
    expect(onSuccess).not.toHaveBeenCalled()
    expect(fieldErrors()).toEqual([expect.stringContaining('当前密码不正确')])
    expect(userStore.mustChangePassword).toBe(true)
  })

  it('clears memory state and asks the page to return to login when the session is lost', async () => {
    mock.onPost(PASSWORD_URL).reply(401, failure('UNAUTHENTICATED', 'Authentication required'))
    const onSessionInvalid = vi.fn()
    open(ChangePasswordForm, { onSessionInvalid })
    const userStore = restoreSession()
    await settle()

    fill('change-current-password', 'Passw0rd!')
    fill('change-new-password', 'NewPass123')
    fill('change-confirm-password', 'NewPass123')
    submit()
    await until(() => onSessionInvalid.mock.calls.length === 1, () => `emits: ${onSessionInvalid.mock.calls.length}`)

    expect(alertText()).toContain('UNAUTHENTICATED')
    expect(userStore.isAuthenticated).toBe(false)
    expect(userStore.csrfToken).toBe('')
    expect(statusText()).toContain('登录状态已失效')
  })

  it('cannot be submitted while the session state has not been restored', async () => {
    mock.onPost(PASSWORD_URL).reply(200, PASSWORD_OK)
    const root = open(ChangePasswordForm, { canSubmit: false })
    await settle()

    const button = root.querySelector<HTMLButtonElement>('button[type="submit"]')
    expect(button?.disabled).toBe(true)
    expect(root.querySelector<HTMLInputElement>('#change-new-password')?.disabled).toBe(true)

    fill('change-current-password', 'Passw0rd!')
    fill('change-new-password', 'NewPass123')
    fill('change-confirm-password', 'NewPass123')
    submit()
    button?.click()
    await settle()

    expect(calls('post', PASSWORD_URL)).toHaveLength(0)
    expect(useUserStore().isAuthenticated).toBe(false)
    expect(statusText()).toContain('修改密码后当前会话继续有效')
  })

  it('keeps all three password fields masked without a visibility toggle', async () => {
    const root = open(ChangePasswordForm, { forced: true })
    await settle()

    expect(root.querySelectorAll('input[type="password"]')).toHaveLength(3)
    expect(root.querySelectorAll('input[type="text"]')).toHaveLength(0)
    expect(root.querySelector('.password-toggle')).toBeNull()
  })
})

describe('login and change password page navigation', () => {
  let router: ReturnType<typeof createAppRouter> | null = null

  async function openPage(component: Component, initial: string): Promise<HTMLElement> {
    host = document.createElement('div')
    document.body.appendChild(host)
    const pinia = createPinia()
    setActivePinia(pinia)
    router = createAppRouter(createMemoryHistory())
    app = createApp({ render: (): VNode => h(component) })
    app.use(pinia)
    app.use(router)
    app.use(ElementPlus)
    await router.push(initial)
    await router.isReady()
    app.mount(host)
    await settle()
    return host
  }

  const waitPath = (path: string) =>
    until(
      () => router?.currentRoute.value.path === path,
      () => `route: ${router?.currentRoute.value.fullPath}`,
    )

  async function submitLogin(): Promise<void> {
    await waitCsrfCalls(1)
    fill('login-username', 'employee')
    fill('login-password', 'Passw0rd!')
    submit()
  }

  afterEach(() => {
    router = null
  })

  it('returns to the original internal target after login', async () => {
    mock.onGet(CSRF_URL).reply(200, CSRF_OK)
    mock.onPost(LOGIN_URL).reply(200, LOGIN_OK)
    await openPage(LoginView, '/login?redirect=/employee/dashboard')

    await submitLogin()
    await waitPath('/employee/dashboard')
    expect(useUserStore().isAuthenticated).toBe(true)
  })

  it('routes a forced password change through the change password page and keeps the target', async () => {
    mock.onGet(CSRF_URL).reply(200, CSRF_OK)
    mock.onPost(LOGIN_URL).reply(
      200,
      {
        ...LOGIN_OK,
        data: { ...LOGIN_OK.data, user: { ...LOGIN_OK.data.user, mustChangePassword: true }, homePath: '/employee/dashboard' },
      },
    )
    await openPage(LoginView, '/login?redirect=/lecturer/dashboard')

    await submitLogin()
    await waitPath('/change-password')
    expect(router?.currentRoute.value.query.redirect).toBe('/lecturer/dashboard')
    expect(useUserStore().mustChangePassword).toBe(true)
  })

  it('ignores an external redirect query and uses the server home path', async () => {
    mock.onGet(CSRF_URL).reply(200, CSRF_OK)
    mock.onPost(LOGIN_URL).reply(200, LOGIN_OK)
    await openPage(LoginView, '/login?redirect=https://evil.example/path')

    await submitLogin()
    await waitPath('/employee/dashboard')
    expect(router?.currentRoute.value.fullPath).not.toContain('evil.example')
  })

  it('lands on the original target after a successful password change', async () => {
    mock.onPost(PASSWORD_URL).reply(200, PASSWORD_OK)
    await openPage(ChangePasswordView, '/change-password?redirect=/employee/dashboard')
    const userStore = restoreSession()
    await settle()

    fill('change-current-password', 'Passw0rd!')
    fill('change-new-password', 'NewPass123')
    fill('change-confirm-password', 'NewPass123')
    submit()
    await waitPath('/employee/dashboard')
    expect(userStore.mustChangePassword).toBe(false)
    expect(userStore.csrfToken).toBe('rotated-token')
  })

  it('offers a login entry when the session state is missing and keeps the target', async () => {
    await openPage(ChangePasswordView, '/change-password?redirect=/lecturer/dashboard')

    expect(text()).toContain('会话状态尚未恢复')
    expect(host?.querySelector('#change-new-password')).toBeNull()

    clickButton('.el-alert button')
    await waitPath('/login')
    expect(router?.currentRoute.value.query.redirect).toBe('/lecturer/dashboard')
  })

  it('returns to the workbench when the password change is voluntary', async () => {
    await openPage(ChangePasswordView, '/change-password')
    const userStore = restoreSession({ mustChangePassword: false })
    await settle()

    expect(text()).toContain('更新当前账号的登录密码')
    expect(host?.querySelectorAll('.page-heading')).toHaveLength(1)
    expect(host?.querySelector('.password-panel')).not.toBeNull()
    expect(host?.querySelectorAll('input[type="password"]')).toHaveLength(3)
    expect(userStore.isAuthenticated).toBe(true)
    clickButton('.password-heading .page-actions button')
    await waitPath('/employee/dashboard')
  })
})
