import type { RouteRecordRaw } from 'vue-router'

import StatisticsView from '@/pages/admin/StatisticsView.vue'
import { PERMISSIONS } from './permissions'

export const adminStatisticsRoutes: RouteRecordRaw[] = [
  {
    path: '/admin/statistics',
    name: 'admin-statistics',
    component: StatisticsView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.statsAll] },
  },
]
