import type { RouteRecordRaw } from 'vue-router'

import { PERMISSIONS } from './permissions'

export const adminStatisticsRoutes: RouteRecordRaw[] = [
  {
    path: '/admin/statistics',
    name: 'admin-statistics',
    component: () => import('@/pages/admin/StatisticsView.vue'),
    meta: { requiresAuth: true, permissions: [PERMISSIONS.statsAll] },
  },
]
