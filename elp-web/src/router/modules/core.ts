import type { RouteRecordRaw } from 'vue-router'

import ChangePasswordView from '@/pages/ChangePasswordView.vue'
import ForbiddenView from '@/pages/ForbiddenView.vue'
import LoginView from '@/pages/LoginView.vue'
import NetworkErrorView from '@/pages/NetworkErrorView.vue'
import NotFoundView from '@/pages/NotFoundView.vue'
import ScaffoldView from '@/pages/ScaffoldView.vue'

import { adminCoreRoutes } from './admin-core'
import { adminCourseRoutes } from './admin-courses'
import { adminStatisticsRoutes } from './admin-statistics'
import { coursePreviewRoutes } from './course-preview'
import { courseLearningRoutes } from './course-learning'
import { coursesRoutes } from './courses'
import { employeeRoutes } from './employee'
import { lecturerRoutes } from './lecturer'
import { lecturerStatisticsRoutes } from './lecturer-statistics'

/**
 * 核心路由模块（严格对齐任务书 1210 与开题报告 1221）。
 *
 * 已移除用户管理、个人资料编辑与选做测验路由。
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

export const P1_ROUTE_MODULES: RouteRecordRaw[][] = []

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
      if (typeof route.name === 'string') {
        if (registered.has(route.name)) continue
        registered.add(route.name)
      }
      flattened.push(route)
    }
  }
  return [...flattened, catchAllRoute]
}
