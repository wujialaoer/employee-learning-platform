import type { AxiosError } from 'axios'

import { ApiError, apiClient, clearCsrfToken, setCsrfToken } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'
import type { UserSummary } from '@/stores/user'

import { DEFAULT_HOME_PATH, isSafeInternalPath } from './redirect'
import type {
  AuthErrorDisplay,
  AuthSessionSink,
  AuthUserData,
  ChangePasswordPayload,
  CsrfData,
  LoginData,
  LoginPayload,
  LoginResult,
  PasswordChangeData,
  PasswordChangeResult,
} from './types'

/**
 * 认证接口封装：`GET /auth/csrf`、`POST /auth/login`、`POST /users/me/password`。
 *
 * 令牌策略（AGENTS.md §4.1、《前端页面规划》§7.1）：
 * - CSRF Token 与会话到期时间只保存在模块级内存和 Pinia Store 内存中；
 * - 不写入 localStorage、sessionStorage、IndexedDB、URL 或日志；
 * - 写请求统一由 `apiClient` 拦截器附加 `X-CSRF-Token`，本模块不自动重放任何写请求。
 */

export const USERNAME_MIN_LENGTH = 3
export const USERNAME_MAX_LENGTH = 50
export const PASSWORD_MIN_LENGTH = 8
export const PASSWORD_MAX_LENGTH = 64

const LOGIN_PATH = '/auth/login'
const CSRF_PATH = '/auth/csrf'
const PASSWORD_PATH = '/users/me/password'

const CSRF_FAILURE_CODES: readonly string[] = ['CSRF_TOKEN_MISSING', 'CSRF_TOKEN_INVALID']
const SESSION_LOST_CODES: readonly string[] = ['UNAUTHENTICATED', 'ACCOUNT_DISABLED']

/** 会话到期时间的内存副本，仅用于页面到期提示。 */
let inMemorySessionExpiresAt = ''

/**
 * 认证代次用于否决迟到响应：登录、恢复会话或退出都会推进代次。
 * CSRF 请求使用 single-flight，避免登录页首次取令牌与提交登录并发重复请求。
 */
let authGeneration = 0
let csrfRequest: Promise<CsrfData> | null = null
let csrfAbortController: AbortController | null = null

/** 新会话建立或令牌轮换后，使所有预登录/旧会话请求失效。 */
export function markSessionEstablished(): void {
  authGeneration += 1
  csrfAbortController?.abort()
  csrfRequest = null
  csrfAbortController = null
}

export function getSessionExpiresAt(): string {
  return inMemorySessionExpiresAt
}

/** 清空认证域内存状态；令牌和到期时间都不落任何本地存储。 */
export function clearAuthMemory(): void {
  authGeneration += 1
  csrfAbortController?.abort()
  csrfRequest = null
  csrfAbortController = null
  inMemorySessionExpiresAt = ''
  clearCsrfToken()
}

function assertCurrentGeneration(generation: number): void {
  if (generation !== authGeneration) {
    throw new ApiError('会话已变化，请重新操作。', 'SESSION_SUPERSEDED')
  }
}

function readExpiresAt(value: unknown): string {
  return typeof value === 'string' ? value : ''
}

/**
 * 把 Token 同时交给统一 API 客户端和用户 Store，两边都只存在于内存。
 * 已有会话时通过公开的 `setSession` 更新；预登录阶段还没有用户，只同步 Store 的
 * 内存令牌字段，不伪造用户状态。
 */
export function applyCsrfToken(token: string, sink?: AuthSessionSink | null): void {
  setCsrfToken(token)
  if (!sink) return
  if (sink.user) sink.setSession({ user: sink.user, csrfToken: token })
  else sink.csrfToken = token
}

/** 后端 `UserData` 映射到 Store 的 `UserSummary`；`homePath` 先过站内白名单。 */
export function toUserSummary(user: AuthUserData, homePath: string): UserSummary {
  const candidate = typeof homePath === 'string' ? homePath.trim() : ''
  return {
    id: user.id,
    username: user.username,
    displayName: user.displayName,
    roles: user.roles.map((role) => ({ code: role.code, name: role.name })),
    permissions: [...user.permissions],
    mustChangePassword: user.mustChangePassword,
    version: user.version,
    homePath: isSafeInternalPath(candidate) ? candidate : DEFAULT_HOME_PATH,
  }
}

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined, fallbackCode: string): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', fallbackCode)
  }
  return data
}

/**
 * 取得预登录 CSRF Token 并写入内存。
 * 只在登录页调用：登录后的写请求必须使用会话绑定的 Token（来自登录或 `GET /users/me` 响应），
 * 用预登录 Token 覆盖会破坏已认证会话。
 */
export async function fetchCsrfToken(sink?: AuthSessionSink | null): Promise<CsrfData> {
  if (csrfRequest) return csrfRequest

  const generation = authGeneration
  const controller = new AbortController()
  csrfAbortController = controller
  const request = (async () => {
    const response = await apiClient.get<ApiEnvelope<CsrfData>>(CSRF_PATH, {
      signal: controller.signal,
    })
    const data = unwrapData<CsrfData>(response.data, 'CSRF_TOKEN_MISSING')
    if (typeof data.csrfToken !== 'string' || data.csrfToken.length === 0) {
      clearAuthMemory()
      throw new ApiError('CSRF token is missing in the response', 'CSRF_TOKEN_MISSING')
    }
    assertCurrentGeneration(generation)
    applyCsrfToken(data.csrfToken, sink)
    return data
  })()
  csrfRequest = request

  try {
    return await request
  } finally {
    if (csrfRequest === request) csrfRequest = null
    if (csrfAbortController === controller) csrfAbortController = null
  }
}

/** 账号密码登录；成功后轮换内存 Token 并写入用户会话。 */
export async function login(
  payload: LoginPayload,
  sink?: AuthSessionSink | null,
): Promise<LoginResult> {
  const generation = authGeneration
  const response = await apiClient.post<ApiEnvelope<LoginData>>(LOGIN_PATH, {
    username: payload.username.trim(),
    password: payload.password,
  })
  const data = unwrapData<LoginData>(response.data, 'INTERNAL_ERROR')
  if (!data.user || typeof data.csrfToken !== 'string' || data.csrfToken.length === 0) {
    throw new ApiError('登录响应缺少会话信息', 'INTERNAL_ERROR')
  }
  assertCurrentGeneration(generation)

  const user = toUserSummary(data.user, data.homePath)
  inMemorySessionExpiresAt = readExpiresAt(data.sessionExpiresAt)
  setCsrfToken(data.csrfToken)
  markSessionEstablished()
  sink?.setSession({ user, csrfToken: data.csrfToken })

  return {
    user,
    homePath: user.homePath,
    mustChangePassword: user.mustChangePassword,
    sessionExpiresAt: inMemorySessionExpiresAt,
  }
}

/**
 * 修改密码。成功后服务端轮换 Session 与 CSRF，前端只更新内存令牌并把
 * `mustChangePassword` 更新为服务端返回值，用户无需重新登录。
 */
export async function changePassword(
  payload: ChangePasswordPayload,
  sink?: AuthSessionSink | null,
): Promise<PasswordChangeResult> {
  const generation = authGeneration
  const response = await apiClient.post<ApiEnvelope<PasswordChangeData>>(PASSWORD_PATH, {
    currentPassword: payload.currentPassword,
    newPassword: payload.newPassword,
  })
  const data = unwrapData<PasswordChangeData>(response.data, 'INTERNAL_ERROR')
  if (typeof data.csrfToken !== 'string' || data.csrfToken.length === 0) {
    throw new ApiError('改密响应缺少 CSRF 令牌', 'INTERNAL_ERROR')
  }
  assertCurrentGeneration(generation)

  const mustChangePassword = data.mustChangePassword === true
  const homePath = sink?.user?.homePath ?? DEFAULT_HOME_PATH
  inMemorySessionExpiresAt = readExpiresAt(data.sessionExpiresAt)
  setCsrfToken(data.csrfToken)
  markSessionEstablished()
  if (sink?.user) {
    sink.setSession({ user: { ...sink.user, mustChangePassword }, csrfToken: data.csrfToken })
  }

  return { homePath, mustChangePassword, sessionExpiresAt: inMemorySessionExpiresAt }
}

/** CSRF 校验失败：需要重新取得 Token 并提示用户手动重新提交。 */
export function isCsrfFailure(error: unknown): boolean {
  return error instanceof ApiError && CSRF_FAILURE_CODES.includes(error.code)
}

/** 会话已失效或被停用：需要清理内存状态并回到登录页。 */
export function isSessionLost(error: unknown): boolean {
  if (error instanceof ApiError) {
    return error.status === 401 || SESSION_LOST_CODES.includes(error.code)
  }
  if (!error || typeof error !== 'object') return false
  const candidate = error as { status?: unknown; response?: { status?: unknown } }
  return candidate.status === 401 || candidate.response?.status === 401
}

const GENERIC_FAILURE_MESSAGE = '操作未能完成，请稍后重试。'

const AUTH_ERROR_MESSAGES: Record<string, string> = {
  CSRF_TOKEN_MISSING: '缺少安全校验令牌，页面已重新获取，请再次提交。',
  CSRF_TOKEN_INVALID: '安全校验已过期或已被使用，页面已重新获取令牌，请再次提交。',
  INVALID_CREDENTIALS: '账号或密码错误，请重新输入。',
  ACCOUNT_DISABLED: '该账号已停用，请联系系统管理员。',
  UNAUTHENTICATED: '登录状态已失效，请重新登录。',
  FIRST_LOGIN_PASSWORD_CHANGE_REQUIRED: '首次登录必须先修改初始密码。',
  RATE_LIMITED: '操作过于频繁，请稍后再试。',
  VERSION_CONFLICT: '数据已被他人修改，请重新加载最新数据后再提交。',
  SERVICE_UNAVAILABLE: '服务暂时不可用，请稍后重试。',
  INTERNAL_ERROR: '服务暂时无法处理该请求，请稍后重试。',
  VALIDATION_ERROR: '请求参数校验失败，请检查输入内容。',
  INVALID_REQUEST: '请求参数不合法，请检查输入内容。',
  INVALID_RESPONSE: '服务端响应格式不正确，请稍后重试。',
}

const FIELD_MESSAGES: Record<string, string> = {
  username: '账号格式不正确：长度需为 3～50 个字符。',
  currentPassword: '当前密码不正确，请重新输入。',
  newPassword: `新密码不符合密码策略：长度 ${PASSWORD_MIN_LENGTH}～${PASSWORD_MAX_LENGTH} 位，且至少包含字母和数字。`,
}

const FIELD_LABELS: Record<string, string> = {
  username: '账号',
  currentPassword: '当前密码',
  newPassword: '新密码',
  confirmPassword: '确认新密码',
  password: '密码',
}

function fieldOf(error: ApiError): string | undefined {
  const candidate = error.errors?.[0]?.field
  return typeof candidate === 'string' && candidate.length > 0 ? candidate : undefined
}

/**
 * 把后端错误码映射为中文提示（《前端页面规划》§12.1）。
 * 只输出稳定错误码与业务文案，不返回堆栈、SQL、内部地址或令牌内容。
 */
export function describeAuthError(error: unknown): AuthErrorDisplay {
  if (error instanceof ApiError) {
    const field = fieldOf(error)
    if (error.code === 'VALIDATION_ERROR' || error.code === 'INVALID_REQUEST') {
      if (field && FIELD_MESSAGES[field]) {
        return { code: error.code, field, message: FIELD_MESSAGES[field] as string }
      }
      const label = field ? FIELD_LABELS[field] : undefined
      return {
        code: error.code,
        field,
        message: label ? `${label}填写不正确，请检查后重试。` : (AUTH_ERROR_MESSAGES[error.code] as string),
      }
    }
    const known = AUTH_ERROR_MESSAGES[error.code]
    if (known) {
      return { code: error.code, field: error.code === 'INVALID_CREDENTIALS' ? 'username' : field, message: known }
    }
    return { code: error.code, field, message: GENERIC_FAILURE_MESSAGE }
  }

  const axiosError = error as AxiosError
  if (axiosError && typeof axiosError === 'object' && axiosError.isAxiosError === true) {
    if (axiosError.code === 'ECONNABORTED' || axiosError.code === 'ETIMEDOUT') {
      return { code: 'NETWORK_TIMEOUT', message: '请求超时，请检查网络后重试。' }
    }
    if (!axiosError.response) {
      return { code: 'NETWORK_ERROR', message: '网络连接异常，请检查网络后重试。' }
    }
    const status = axiosError.response.status
    const byStatus: Record<number, string> = {
      401: AUTH_ERROR_MESSAGES['UNAUTHENTICATED'] as string,
      403: '当前操作没有权限，请确认账号状态后重试。',
      404: '资源不存在或不可见。',
      429: AUTH_ERROR_MESSAGES['RATE_LIMITED'] as string,
      503: AUTH_ERROR_MESSAGES['SERVICE_UNAVAILABLE'] as string,
    }
    return { code: `HTTP_${status}`, message: byStatus[status] ?? GENERIC_FAILURE_MESSAGE }
  }

  return { code: 'UNKNOWN', message: GENERIC_FAILURE_MESSAGE }
}

export interface LoginFieldErrors {
  username?: string
  password?: string
}

/** 登录表单校验：与后端 `LoginRequest` 的字段约束一致，不额外收紧。 */
export function validateLoginInput(value: {
  username: string
  password: string
}): LoginFieldErrors {
  const errors: LoginFieldErrors = {}
  const username = typeof value.username === 'string' ? value.username.trim() : ''
  if (username.length === 0) {
    errors.username = '请输入账号。'
  } else if (username.length < USERNAME_MIN_LENGTH) {
    errors.username = `账号长度不能少于 ${USERNAME_MIN_LENGTH} 个字符。`
  } else if (username.length > USERNAME_MAX_LENGTH) {
    errors.username = `账号长度不能超过 ${USERNAME_MAX_LENGTH} 个字符。`
  }

  if (typeof value.password !== 'string' || value.password.length === 0) {
    errors.password = '请输入密码。'
  }
  return errors
}

export interface PasswordFieldErrors {
  currentPassword?: string
  newPassword?: string
  confirmPassword?: string
}

/**
 * 改密表单校验：新密码策略与后端 `password_policy_error` 一致
 * （8～64 位，至少包含一个字母和一个数字），确认密码只做本地一致性校验。
 */
export function validatePasswordChangeInput(value: {
  currentPassword: string
  newPassword: string
  confirmPassword: string
}): PasswordFieldErrors {
  const errors: PasswordFieldErrors = {}

  if (typeof value.currentPassword !== 'string' || value.currentPassword.length === 0) {
    errors.currentPassword = '请输入当前密码。'
  }

  const next = typeof value.newPassword === 'string' ? value.newPassword : ''
  if (next.length === 0) {
    errors.newPassword = '请输入新密码。'
  }

  const nextLength = Array.from(next).length
  if (nextLength > 0 && nextLength < PASSWORD_MIN_LENGTH) {
    errors.newPassword = `新密码长度必须为 ${PASSWORD_MIN_LENGTH}～${PASSWORD_MAX_LENGTH} 个字符。`
  } else if (nextLength > PASSWORD_MAX_LENGTH) {
    errors.newPassword = `新密码长度必须为 ${PASSWORD_MIN_LENGTH}～${PASSWORD_MAX_LENGTH} 个字符。`
  } else if (nextLength > 0 && !/\p{L}/u.test(next)) {
    errors.newPassword = '新密码必须包含至少一个字母。'
  } else if (nextLength > 0 && !/\p{Nd}/u.test(next)) {
    errors.newPassword = '新密码必须包含至少一个数字。'
  }

  if (typeof value.confirmPassword !== 'string' || value.confirmPassword.length === 0) {
    errors.confirmPassword = '请再次输入新密码。'
  } else if (value.confirmPassword !== next) {
    errors.confirmPassword = '两次输入的新密码不一致。'
  }
  return errors
}

/** 首个错误字段标签，用于状态区提示并把焦点定位到第一个错误。 */
export function firstFieldError<T extends object>(errors: T): (keyof T & string) | undefined {
  const entry = Object.entries(errors).find(([, message]) => typeof message === 'string' && message.length > 0)
  return entry ? (entry[0] as keyof T & string) : undefined
}

export function fieldLabel(field: string): string {
  return FIELD_LABELS[field] ?? field
}
