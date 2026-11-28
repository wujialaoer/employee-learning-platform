import type { RouteRecordRaw } from 'vue-router'

import StatisticsView from '@/pages/lecturer/StatisticsView.vue'
import { PERMISSIONS } from './permissions'

export const lecturerStatisticsRoutes: RouteRecordRaw[] = [
  {
    path: '/lecturer/statistics',
    name: 'lecturer-statistics',
    component: StatisticsView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.statsOwnCourses] },
  },
]
