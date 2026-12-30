import type { RouteRecordRaw } from 'vue-router'

import { PERMISSIONS } from './permissions'

export const lecturerStatisticsRoutes: RouteRecordRaw[] = [
  {
    path: '/lecturer/statistics',
    name: 'lecturer-statistics',
    component: () => import('@/pages/lecturer/StatisticsView.vue'),
    meta: { requiresAuth: true, permissions: [PERMISSIONS.statsOwnCourses] },
  },
]
