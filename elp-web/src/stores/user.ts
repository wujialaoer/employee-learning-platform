import { defineStore } from 'pinia'

import { clearAuthMemory, getSessionExpiresAt, toUserSummary } from '@/api/auth/auth'
import type { AccountStatus, AuthUserData } from '@/api/auth/types'
import {
  ApiError,
  apiClient,
  clearUserScopedBrowserState,
  setCsrfToken,
  setSessionCleanupHandler,
} from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

export type { AccountStatus }

export interface RoleSummary {
  code: string
  name: string
}

export interface UserSummary {
  id: string
  username: string
  displayName: string
  roles: RoleSummary[]
  permissions: string[]
  mustChangePassword: boolean
  version: number
  homePath: string
  /** 账号状态；P0-02A 登录映射不携带该字段，恢复会话与后续页面写入。缺省视为 ENABLED。 */
  status?: AccountStatus
}

/** `GET /users/me` 的 `data`（API §6.3）：用户模型加会话恢复字段。 */
export interface CurrentUserData extends AuthUserData {
  csrfToken: string
  sessionExpiresAt: string
  homePath: string
  createdAt?: string
}

export interface SessionPayload {
  user: UserSummary
  csrfToken: string
  sessionExpiresAt?: string
}

export type RestoreSessionResult =
  | { status: 'authenticated'; user: UserSummary }
  | { status: 'unauthenticated' }
  | { status: 'error'; code: string }

const ME_PATH = '/users/me'

/**
 * 用户会话 Store：只保存在内存，不落任何本地存储（AGENTS.md §5.4）。
 * CSRF Token 写入 Store 的同时必须同步统一 API 客户端，保证写请求头一致。
 */
export const useUserStore = defineStore('user', {
  state: () => ({
    user: null as UserSummary | null,
    csrfToken: '',
    /** 账号状态，来自 `GET /users/me`；未知时按 ENABLED 处理。 */
    status: 'ENABLED' as AccountStatus,
    /** 会话到期时间（ISO 8601 字符串），仅用于内存中的到期提示。 */
    sessionExpiresAt: '',
    /** 是否已经通过 `GET /users/me` 或登录建立服务端确认的会话。 */
    sessionRestored: false,
  }),
  getters: {
    isAuthenticated: (state) => state.user !== null && state.status !== 'DISABLED',
    mustChangePassword: (state) => state.user?.mustChangePassword ?? false,
    homePath: (state) => state.user?.homePath || '/employee/dashboard',
    permissions: (state) => state.user?.permissions ?? [],
  },
  actions: {
    setSession(payload: SessionPayload): void {
      this.user = payload.user
      this.csrfToken = payload.csrfToken
      this.status = payload.user.status ?? 'ENABLED'
      this.sessionRestored = true
      if (typeof payload.sessionExpiresAt === 'string') {
        this.sessionExpiresAt = payload.sessionExpiresAt
      } else {
        this.sessionExpiresAt = getSessionExpiresAt()
      }
      setCsrfToken(payload.csrfToken)
    },

    clearSession(): void {
      this.user = null
      this.csrfToken = ''
      this.status = 'ENABLED'
      this.sessionExpiresAt = ''
      this.sessionRestored = false
      clearAuthMemory()
      // 会话丢失统一清理用户域浏览器存储（sessionKey 与待同步事件），覆盖
      // 403 ACCOUNT_DISABLED 等不经过 401 拦截器的路径（前端规划 §6.7）。
      clearUserScopedBrowserState()
    },

    /** 单个权限代码判断；权限并集由服务端 `permissions` 数组给出，前端不再算角色。 */
    hasPermission(code: string): boolean {
      return (this.user?.permissions ?? []).includes(code)
    },

    /** 任一命中即可（路由 `permissions` 元数据默认语义）。空列表视为放行。 */
    hasAnyPermission(codes: readonly string[]): boolean {
      if (codes.length === 0) return true
      return codes.some((code) => this.hasPermission(code))
    },

    /** 全部命中才放行。 */
    hasAllPermissions(codes: readonly string[]): boolean {
      return codes.every((code) => this.hasPermission(code))
    },

    /**
     * 刷新/深链时恢复服务端会话（API §6.3、前端 §4.6）。
     * - `force=true` 时即使已有会话也重新拉取；
     * - 成功后把 `user/status/sessionExpiresAt/homePath` 写入 Store，并把 `csrfToken`
     *   同步到 Store 与统一 API 客户端（只存内存）；
     * - 任何失败（含 `ACCOUNT_DISABLED` 防御性检查、响应缺少 `csrfToken` 或
     *   `permissions`）都清理会话并返回稳定结果码，不回显令牌或响应内容。
     */
    async restoreSession(force = false): Promise<RestoreSessionResult> {
      if (!force && this.user && this.sessionRestored) {
        return { status: 'authenticated', user: this.user }
      }
      try {
        const response = await apiClient.get<ApiEnvelope<CurrentUserData>>(ME_PATH)
        const data = response.data?.data
        if (
          !data ||
          !Array.isArray(data.permissions) ||
          typeof data.csrfToken !== 'string' ||
          data.csrfToken.length === 0
        ) {
          this.clearSession()
          return { status: 'error', code: 'INVALID_RESPONSE' }
        }
        if (data.status === 'DISABLED') {
          this.clearSession()
          return { status: 'error', code: 'ACCOUNT_DISABLED' }
        }
        const user: UserSummary = { ...toUserSummary(data, data.homePath), status: data.status }
        this.setSession({
          user,
          csrfToken: data.csrfToken,
          sessionExpiresAt: data.sessionExpiresAt,
        })
        return { status: 'authenticated', user }
      } catch (error) {
        if (error instanceof ApiError) {
          // 服务端已给出业务错误：会话在服务端无效，清理后按未登录处理。
          this.clearSession()
          return { status: 'unauthenticated' }
        }
        // 网络错误/超时/5xx：会话 Cookie 仍然有效，不清理内存与浏览器域状态，
        // 交由路由守卫进入 /network-error 重试（前端规划 §12.1）。
        return { status: 'error', code: 'NETWORK_ERROR' }
      }
    },
  },
})

setSessionCleanupHandler(() => useUserStore().clearSession())
