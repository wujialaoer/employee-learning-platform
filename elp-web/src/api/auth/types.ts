import type { UserSummary } from '@/stores/user'

/**
 * 认证域响应契约，字段来源见《企业员工学习平台后端API接口设计》§6.2、§6.4。
 * 这里只描述后端真实返回的 `data` 结构，不引入前端自造字段。
 */

export type AccountStatus = 'ENABLED' | 'DISABLED'

export interface AuthRoleData {
  code: string
  name: string
}

export interface AuthUserData {
  id: string
  username: string
  displayName: string
  status: AccountStatus
  roles: AuthRoleData[]
  permissions: string[]
  mustChangePassword: boolean
  version: number
}

/** `GET /auth/csrf` 的 `data`。 */
export interface CsrfData {
  csrfToken: string
  expiresAt: string
}

/** `POST /auth/login` 请求体。 */
export interface LoginPayload {
  username: string
  password: string
}

/** `POST /auth/login` 的 `data`。 */
export interface LoginData {
  user: AuthUserData
  csrfToken: string
  sessionExpiresAt: string
  homePath: string
}

/** 登录成功后交给页面层的结果；`homePath` 已按站内白名单校验。 */
export interface LoginResult {
  user: UserSummary
  homePath: string
  mustChangePassword: boolean
  sessionExpiresAt: string
}

/** `POST /users/me/password` 请求体。 */
export interface ChangePasswordPayload {
  currentPassword: string
  newPassword: string
}

/** `POST /users/me/password` 的 `data`。 */
export interface PasswordChangeData {
  csrfToken: string
  sessionExpiresAt: string
  mustChangePassword: boolean
}

/** 改密成功后交给页面层的结果。 */
export interface PasswordChangeResult {
  homePath: string
  mustChangePassword: boolean
  sessionExpiresAt: string
}

/**
 * 认证成功结果写入用户 Store 所需的最小接口。
 * 只使用 `stores/user.ts` 已有的公开 state 和 action，不新增共享动作。
 */
export interface AuthSessionSink {
  readonly user: UserSummary | null
  csrfToken: string
  setSession(payload: { user: UserSummary; csrfToken: string }): void
  clearSession(): void
}

/** 错误提示：文案中文化并定位到首个错误字段，不暴露堆栈、SQL 或内部地址。 */
export interface AuthErrorDisplay {
  code: string
  message: string
  field?: string
}
