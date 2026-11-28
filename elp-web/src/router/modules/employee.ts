import type { RouteRecordRaw } from 'vue-router'

import DashboardView from '@/pages/employee/DashboardView.vue'
import MyLearningView from '@/pages/employee/MyLearningView.vue'

import { PERMISSIONS } from './permissions'

export const employeeRoutes: RouteRecordRaw[] = [
  {
    path: '/employee/dashboard',
    name: 'employee-dashboard',
    component: DashboardView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseLearn] },
  },
  {
    path: '/my-learning',
    name: 'my-learning',
    component: MyLearningView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseLearn] },
  },
]
