import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios'

import { DEFAULT_HOME_PATH, LOGIN_PATH, pathWithoutQuery } from '@/api/auth/redirect'
import { toLoginLocation } from '@/utils/safeRedirect'
import type { ApiErrorBody } from './types'

let csrfToken = ''

const LEARNING_SESSION_KEY = 'elp:learning:sessionKey'
const PENDING_EVENT_PREFIX = 'elp:progress:pending:'
const LOGIN_REQUEST_PATH = '/auth/login'

type SessionCleanupHandler = () => void
let sessionCleanupHandler: SessionCleanupHandler | null = null

export class ApiError extends Error {
  readonly code: string
  readonly requestId?: string
  readonly errors?: ApiErrorBody['errors']
  readonly status?: number

  constructor(
    message: string,
    code: string,
    requestId?: string,
    errors?: ApiErrorBody['errors'],
    status?: number,
  ) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.requestId = requestId
    this.errors = errors
    this.status = status
  }
}

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api/v1',
  withCredentials: true,
  timeout: 15_000,
})

export function setCsrfToken(token: string): void {
  csrfToken = token
}

export function clearCsrfToken(): void {
  csrfToken = ''
}

/**
 * 由用户 Store 注册会话清理入口，避免统一 API 客户端反向导入 Store 形成循环依赖。
 * 401 时先清理客户端自身状态，再执行 Store 清理；未安装 Pinia 时也不阻断回跳。
 */
export function setSessionCleanupHandler(handler: SessionCleanupHandler | null): void {
  sessionCleanupHandler = handler
}

/** 退出、切换账号或会话失效时只清理本平台用户域内的学习与待同步数据。 */
export function clearUserScopedBrowserState(): void {
  if (typeof window === 'undefined') return

  for (const name of ['sessionStorage', 'localStorage'] as const) {
    try {
      const storage = window[name]
      const keys: string[] = []
      for (let index = 0; index < storage.length; index += 1) {
        const key = storage.key(index)
        if (key !== null) keys.push(key)
      }
      for (const key of keys) {
        if (key === LEARNING_SESSION_KEY || key.startsWith(PENDING_EVENT_PREFIX)) {
          storage.removeItem(key)
        }
      }
    } catch {
      // 存储被浏览器禁用或访问被拒绝时，仍需继续清理内存并回登录页。
    }
  }
}

function browserPath(): string {
  return `${window.location.pathname}${window.location.search}${window.location.hash}`
}

/** 生成统一的登录回跳地址；拒绝外域目标，并避免登录页自身形成循环。 */
export function buildLoginRedirectPath(currentPath: string): string | null {
  const page = pathWithoutQuery(currentPath).replace(/\/+$/, '').toLowerCase()
  if (page === LOGIN_PATH) return null

  const location = toLoginLocation(currentPath, DEFAULT_HOME_PATH)
  return `${location.path}?${new URLSearchParams(location.query).toString()}`
}

function isLoginCredentialFailure(error: AxiosError<ApiErrorBody>, body: ApiErrorBody | undefined): boolean {
  const requestPath = error.config?.url?.split('?')[0]
  return requestPath === LOGIN_REQUEST_PATH && body?.code === 'INVALID_CREDENTIALS'
}

function handleUnauthorized(): void {
  clearCsrfToken()
  clearUserScopedBrowserState()
  try {
    sessionCleanupHandler?.()
  } catch {
    // 页面尚未安装 Pinia 时，内存状态会随登录页导航释放，不能阻断统一回跳。
  }

  if (typeof window === 'undefined') return
  const redirectPath = buildLoginRedirectPath(browserPath())
  if (!redirectPath) return
  try {
    window.location.replace(redirectPath)
  } catch {
    // 嵌入环境可能禁止导航；调用方仍收到原始 401 业务错误。
  }
}

apiClient.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const method = config.method?.toUpperCase()
  if (csrfToken && method && !['GET', 'HEAD', 'OPTIONS'].includes(method)) {
    config.headers.set('X-CSRF-Token', csrfToken)
  }
  return config
})

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiErrorBody>) => {
    const body = error.response?.data
    if (error.response?.status === 401 && !isLoginCredentialFailure(error, body)) {
      handleUnauthorized()
    }
    if (body?.code && body.message) {
      return Promise.reject(
        new ApiError(body.message, body.code, body.requestId, body.errors, error.response?.status),
      )
    }
    return Promise.reject(error)
  },
)
