import {
  CHANGE_PASSWORD_PATH,
  LOGIN_PATH,
  changePasswordLocation,
  isSafeInternalPath,
  loginLocation,
  pathWithoutQuery,
  resolveRedirectTarget,
  type InternalRedirectLocation,
} from '@/api/auth/redirect'

/**
 * 路由层安全回跳入口（P0-03B）。
 *
 * 白名单唯一来源是 P0-02A 的 `src/api/auth/redirect.ts`，本模块只做再导出和
 * 路由位置包装，不复制第二套校验逻辑（AGENTS.md §5.4、前端规划 §4.6）。
 */
export {
  AUTH_ONLY_PATHS,
  CHANGE_PASSWORD_PATH,
  DEFAULT_HOME_PATH,
  LOGIN_PATH,
  changePasswordLocation,
  isSafeInternalPath,
  loginLocation,
  pathWithoutQuery,
  resolveRedirectTarget,
} from '@/api/auth/redirect'
export type { InternalRedirectLocation } from '@/api/auth/redirect'

/**
 * 强制改密期间仍然放行的站内路径（API §3.3、前端规划 §4.6）。
 * `/403`、`/404` 是公开状态页，不在本清单；由路由元数据单独声明。
 */
export const FORCED_CHANGE_ALLOW_PATHS: readonly string[] = [CHANGE_PASSWORD_PATH, '/profile']

/**
 * 目标已经在状态页包装里时取出真正的业务目标：
 * `/login?redirect=X` 与 `/change-password?redirect=X` 都只继承 `X`，
 * 避免将状态页自身再次写进回跳参数形成链式目标。
 */
function unwrapStatePageTarget(fullPath: string): string | null {
  const page = pathWithoutQuery(fullPath)
  if (page !== CHANGE_PASSWORD_PATH && page !== LOGIN_PATH) return null
  const queryIndex = fullPath.indexOf('?')
  if (queryIndex < 0) return null
  const nested = new URLSearchParams(fullPath.slice(queryIndex + 1)).get('redirect')
  return typeof nested === 'string' && nested.length > 0 && isSafeInternalPath(nested) ? nested : null
}

export function safeTargetOrHome(fullPath: string, homePath: string): string {
  const nested = unwrapStatePageTarget(fullPath)
  const candidate = nested ?? fullPath
  // 默认黑名单（登录页、改密页）不可作为回跳目标，异常输入回退到安全 homePath。
  return resolveRedirectTarget(candidate, homePath)
}

/** 未登录访问受保护路由：生成 `/login?redirect={安全站内路径}` 位置。 */
export function toLoginLocation(fullPath: string, homePath: string): InternalRedirectLocation {
  return loginLocation(safeTargetOrHome(fullPath, homePath))
}

/** 强制改密拦截：生成 `/change-password?redirect={安全站内路径}` 位置。 */
export function toChangePasswordLocation(fullPath: string, homePath: string): InternalRedirectLocation {
  return changePasswordLocation(safeTargetOrHome(fullPath, homePath))
}
