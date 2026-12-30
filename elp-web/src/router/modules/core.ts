import type { RouteRecordRaw } from 'vue-router'

import { adminCoreRoutes } from './admin-core'
import { adminCourseRoutes } from './admin-courses'
import { adminStatisticsRoutes } from './admin-statistics'
import { coursePreviewRoutes } from './course-preview'
import { courseLearningRoutes } from './course-learning'
import { coursesRoutes } from './courses'
import { employeeRoutes } from './employee'
import { lecturerRoutes } from './lecturer'
import { lecturerStatisticsRoutes } from './lecturer-statistics'

const NotFoundView = () => import('@/pages/NotFoundView.vue')

/**
 * 核心路由模块（1222 收缩版：23 个独立页面 / 24 条显式路由 + `/` 重定向 + 通配 404）。
 *
 * 元数据约定（API §4.1）：
 * - `public`：无需会话即可访问；
 * - `requiresAuth`：受保护路由，守卫先恢复 `GET /users/me` 会话再放行；
 * - `permissions`：API 固定权限代码，任一命中即放行（多角色并集由服务端下发）。
 */
export const coreRoutes: RouteRecordRaw[] = [
  {
    path: '/',
    name: 'scaffold',
    component: () => import('@/pages/ScaffoldView.vue'),
    meta: { public: true },
  },
  {
    path: '/login',
    name: 'login',
    component: () => import('@/pages/LoginView.vue'),
    meta: { public: true },
  },
  {
    path: '/change-password',
    name: 'change-password',
    component: () => import('@/pages/ChangePasswordView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/403',
    name: 'forbidden',
    component: () => import('@/pages/ForbiddenView.vue'),
    meta: { public: true },
  },
  { path: '/404', name: 'not-found', component: NotFoundView, meta: { public: true } },
  {
    path: '/network-error',
    name: 'network-error',
    component: () => import('@/pages/NetworkErrorView.vue'),
    meta: { public: true },
  },
]

export const P0_ROUTE_MODULES: RouteRecordRaw[][] = [
  adminCoreRoutes,
  adminCourseRoutes,
  adminStatisticsRoutes,
  lecturerRoutes,
  lecturerStatisticsRoutes,
  coursePreviewRoutes,
  courseLearningRoutes,
  coursesRoutes,
  employeeRoutes,
]

/** 通配兜底路由必须排在所有模块之后，未匹配路径统一进入 404 视图。 */
export const catchAllRoute: RouteRecordRaw = {
  path: '/:pathMatch(.*)*',
  name: 'catch-all',
  component: NotFoundView,
}

export function buildCoreRoutes(): RouteRecordRaw[] {
  const registered = new Set<string>()
  const flattened: RouteRecordRaw[] = []
  for (const group of [coreRoutes, ...P0_ROUTE_MODULES]) {
    for (const route of group) {
      // 后续模块重复注册同名路由时忽略并保留先注册的记录，避免双份守卫入口。
      if (typeof route.name === 'string') {
        if (registered.has(route.name)) continue
        registered.add(route.name)
      }
      flattened.push(route)
    }
  }
  return [...flattened, catchAllRoute]
}
