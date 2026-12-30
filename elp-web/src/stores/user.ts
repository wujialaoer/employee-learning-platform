import { defineStore } from 'pinia'

import {
  clearAuthMemory,
  getSessionExpiresAt,
  isSessionLost,
  markSessionEstablished,
  toUserSummary,
} from '@/api/auth/auth'
import type { AccountStatus, AuthUserData } from '@/api/auth/types'
import {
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

interface RestoreOperation {
  promise: Promise<RestoreSessionResult>
  controller: AbortController
}

/** 每个 Store 实例只允许一个进行中的会话恢复请求。 */
const restoreOperations = new WeakMap<object, RestoreOperation>()

function abortRestoreOperation(store: object): void {
  const operation = restoreOperations.get(store)
  if (!operation) return
  operation.controller.abort()
  restoreOperations.delete(store)
}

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
    /** 每次建立、轮换或清理会话时推进，用于否决迟到的认证响应。 */
    sessionGeneration: 0,
  }),
  getters: {
    isAuthenticated: (state) => state.user !== null && state.status !== 'DISABLED',
    mustChangePassword: (state) => state.user?.mustChangePassword ?? false,
    homePath: (state) => state.user?.homePath || '/employee/dashboard',
    permissions: (state) => state.user?.permissions ?? [],
  },
  actions: {
    setSession(payload: SessionPayload): void {
      this.sessionGeneration += 1
      abortRestoreOperation(this)
      markSessionEstablished()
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
      this.sessionGeneration += 1
      abortRestoreOperation(this)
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
     * - 同一 Store 的并发恢复请求 single-flight，并可被会话清理中止；
     * - 只有 401 或明确认证失效码才清理会话；
     * - 5xx/429/网络错误保留内存与学习域数据，交给路由进入重试页。
     */
    async restoreSession(force = false): Promise<RestoreSessionResult> {
      if (!force && this.isAuthenticated && this.sessionRestored) {
        return { status: 'authenticated', user: this.user as UserSummary }
      }

      const existing = restoreOperations.get(this)
      if (existing) return existing.promise

      const generation = this.sessionGeneration
      const controller = new AbortController()
      const currentResult = (): RestoreSessionResult =>
        this.isAuthenticated && this.user
          ? { status: 'authenticated', user: this.user }
          : { status: 'unauthenticated' }

      const promise = (async (): Promise<RestoreSessionResult> => {
        try {
          const response = await apiClient.get<ApiEnvelope<CurrentUserData>>(ME_PATH, {
            signal: controller.signal,
          })
          if (generation !== this.sessionGeneration || controller.signal.aborted) {
            return currentResult()
          }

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
          if (generation !== this.sessionGeneration || controller.signal.aborted) {
            return currentResult()
          }
          if (isSessionLost(error)) {
            this.clearSession()
            return { status: 'unauthenticated' }
          }
          return { status: 'error', code: 'NETWORK_ERROR' }
        }
      })()

      restoreOperations.set(this, { promise, controller })
      try {
        return await promise
      } finally {
        if (restoreOperations.get(this)?.promise === promise) {
          restoreOperations.delete(this)
        }
      }
    },
  },
})

setSessionCleanupHandler(() => useUserStore().clearSession())
