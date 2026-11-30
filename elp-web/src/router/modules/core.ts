import type { RouteRecordRaw } from 'vue-router'

import ChangePasswordView from '@/pages/ChangePasswordView.vue'
import ForbiddenView from '@/pages/ForbiddenView.vue'
import LoginView from '@/pages/LoginView.vue'
import NetworkErrorView from '@/pages/NetworkErrorView.vue'
import NotFoundView from '@/pages/NotFoundView.vue'
import ScaffoldView from '@/pages/ScaffoldView.vue'

import { adminCommentRoutes } from './admin-comments'
import { adminCoreRoutes } from './admin-core'
import { adminCourseRoutes } from './admin-courses'
import { adminStatisticsRoutes } from './admin-statistics'
import { adminUserRoutes } from './admin-users'
import { coursePreviewRoutes } from './course-preview'
import { courseLearningRoutes } from './course-learning'
import { coursesRoutes } from './courses'
import { employeeRoutes } from './employee'
import { lecturerRoutes } from './lecturer'
import { lecturerCommentRoutes } from './lecturer-comments'
import { lecturerStatisticsRoutes } from './lecturer-statistics'
import { profileRoutes } from './profile'
import { quizRoutes } from './quiz'

/**
 * 核心路由模块（P0-03B）。
 *
 * 只注册当前已存在页面的 P0 路由；后续业务页面由各页面卡提供路由模块，
 * 由整合所有者在 `P0_ROUTE_MODULES` 中统一注册。已实现的 P1 用户管理与测验路由放入
 * `P1_ROUTE_MODULES`；未匹配路径仍经通配路由进入 `/404`。
 *
 * 元数据约定（API §4.1）：
 * - `public`：无需会话即可访问；
 * - `requiresAuth`：受保护路由，守卫先恢复 `GET /users/me` 会话再放行；
 * - `permissions`：API 固定权限代码，任一命中即放行（多角色并集由服务端下发）。
 */
export const coreRoutes: RouteRecordRaw[] = [
  { path: '/', name: 'scaffold', component: ScaffoldView, meta: { public: true } },
  { path: '/login', name: 'login', component: LoginView, meta: { public: true } },
  {
    path: '/change-password',
    name: 'change-password',
    component: ChangePasswordView,
    meta: { requiresAuth: true },
  },
  { path: '/403', name: 'forbidden', component: ForbiddenView, meta: { public: true } },
  { path: '/404', name: 'not-found', component: NotFoundView, meta: { public: true } },
  {
    path: '/network-error',
    name: 'network-error',
    component: NetworkErrorView,
    meta: { public: true },
  },
]

/**
 * P0 路由模块注册表。整合所有者在此追加后续页面卡提供的模块；
 * 空数组是刻意状态：当前没有其他已实现的 P0 页面。
 */
export const P0_ROUTE_MODULES: RouteRecordRaw[][] = [
  adminCoreRoutes,
  adminCourseRoutes,
  adminStatisticsRoutes,
  profileRoutes,
  lecturerRoutes,
  lecturerCommentRoutes,
  lecturerStatisticsRoutes,
  adminCommentRoutes,
  coursePreviewRoutes,
  courseLearningRoutes,
  coursesRoutes,
  employeeRoutes,
]

export const P1_ROUTE_MODULES: RouteRecordRaw[][] = [
  adminUserRoutes,
  quizRoutes,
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
  for (const group of [coreRoutes, ...P0_ROUTE_MODULES, ...P1_ROUTE_MODULES]) {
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
