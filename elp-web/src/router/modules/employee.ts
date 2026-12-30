import type { RouteRecordRaw } from 'vue-router'

import { PERMISSIONS } from './permissions'

export const employeeRoutes: RouteRecordRaw[] = [
  {
    path: '/employee/dashboard',
    name: 'employee-dashboard',
    component: () => import('@/pages/employee/DashboardView.vue'),
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseLearn] },
  },
  {
    path: '/my-learning',
    name: 'my-learning',
    component: () => import('@/pages/employee/MyLearningView.vue'),
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseLearn] },
  },
]
