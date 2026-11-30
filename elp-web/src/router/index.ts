import {
  createRouter,
  createWebHistory,
  type RouteLocationNormalized,
  type RouteRecordRaw,
  type RouterHistory,
} from 'vue-router'

import { buildCoreRoutes } from '@/router/modules/core'
import {
  FORCED_CHANGE_ALLOW_PATHS,
  isSafeInternalPath,
  pathWithoutQuery,
  safeTargetOrHome,
  toChangePasswordLocation,
  toLoginLocation,
} from '@/utils/safeRedirect'
import { useUserStore } from '@/stores/user'

declare module 'vue-router' {
  interface RouteMeta {
    /** 公开路由：无需恢复服务端会话即可访问。 */
    public?: boolean
    /** 受保护路由：守卫先通过 `GET /users/me` 恢复会话再放行。 */
    requiresAuth?: boolean
    /** API §3.1 固定权限代码；任一命中即放行（any-of）。 */
    permissions?: readonly string[]
  }
}

export const routes: RouteRecordRaw[] = buildCoreRoutes()

function requiresGuard(to: RouteLocationNormalized): boolean {
  return to.meta.requiresAuth === true || Array.isArray(to.meta.permissions)
}

/** 状态页保留的原目标：只允许站内路径，供后续页面提供安全返回入口。 */
function fromQuery(fullPath: string): Record<string, string> {
  return isSafeInternalPath(fullPath) ? { from: fullPath } : {}
}

/**
 * 创建应用路由。守卫顺序（API §3.1～§3.3、§4.1；前端规划 §4.6）：
 *
 * 1. `/` 先恢复服务端会话，已登录进入 `homePath`，未登录进入登录页；
 * 2. `/login` 已登录或可恢复会话时按服务端 `homePath` 分流（强制改密期间进改密页）；
 * 3. 公开状态页（`/403`、`/404`、`/network-error`）直接放行；
 * 4. 受保护路由先恢复服务端会话，未登录进入 `/login?redirect={安全站内路径}`；
 * 5. `mustChangePassword=true` 时除 `/change-password`、`/profile` 与状态页外统一跳改密页；
 * 6. 未匹配路由进入 `/404`；已注册 P1 路由仍执行权限与强制改密检查；
 * 7. 已登录但权限代码并集不满足路由元数据时进入 `/403`。
 *
 * 守卫只做展示层分流，不替代后端“角色 + 资源归属 + 状态”校验；
 * 会话恢复失败或账号停用一律清理内存会话并回登录页。
 */
export function createAppRouter(history: RouterHistory = createWebHistory()) {
  const router = createRouter({ history, routes })

  router.beforeEach(async (to) => {
    const userStore = useUserStore()

    if (to.path === '/') {
      if (!userStore.isAuthenticated) {
        const restored = await userStore.restoreSession()
        if (restored.status === 'error' && restored.code === 'NETWORK_ERROR') {
          return { name: 'network-error' }
        }
      }
      if (!userStore.isAuthenticated) return toLoginLocation('/', userStore.homePath)
      if (userStore.mustChangePassword) return { path: '/change-password' }
      return userStore.homePath === '/' ? { path: '/employee/dashboard' } : userStore.homePath
    }

    if (to.name === 'login') {
      const arrivedFromGuard = typeof to.query.redirect === 'string'
      const explicitLogout = to.query.reason === 'logout'
      if (!userStore.isAuthenticated && !arrivedFromGuard && !explicitLogout) {
        await userStore.restoreSession()
      }
      if (userStore.isAuthenticated) {
        return userStore.mustChangePassword ? { path: '/change-password' } : userStore.homePath
      }
      return true
    }

    if (to.meta.public === true) return true

    if (userStore.mustChangePassword && !FORCED_CHANGE_ALLOW_PATHS.includes(pathWithoutQuery(to.fullPath))) {
      return toChangePasswordLocation(to.fullPath, userStore.homePath)
    }

    if (requiresGuard(to)) {
      if (!userStore.isAuthenticated) {
        const restored = await userStore.restoreSession()
        if (restored.status === 'error' && restored.code === 'NETWORK_ERROR') {
          // 网络类错误不等同于未登录：进入可重试状态页；query.redirect 携带
          // 解开状态页包装后的业务目标，供恢复后与页面自身回跳共用。
          return {
            name: 'network-error',
            query: { redirect: safeTargetOrHome(to.fullPath, userStore.homePath) },
          }
        }
        if (restored.status !== 'authenticated') {
          return toLoginLocation(to.fullPath, userStore.homePath)
        }
        if (userStore.mustChangePassword && !FORCED_CHANGE_ALLOW_PATHS.includes(pathWithoutQuery(to.fullPath))) {
          return toChangePasswordLocation(to.fullPath, userStore.homePath)
        }
      }
      const required = to.meta.permissions
      if (required && !userStore.hasAnyPermission(required)) {
        return { name: 'forbidden', query: fromQuery(to.fullPath) }
      }
      return true
    }

    // 未匹配任何已注册路由（含未注册的 P1 路由）：统一进入 404 视图。
    if (to.name === 'catch-all') {
      return userStore.isAuthenticated
        ? { name: 'not-found', query: fromQuery(to.fullPath) }
        : { name: 'not-found' }
    }
    return true
  })

  return router
}

export default createAppRouter()
