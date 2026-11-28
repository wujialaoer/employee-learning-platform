import type { RouteRecordRaw } from 'vue-router'

import CourseAuditListView from '@/pages/admin/CourseAuditListView.vue'
import DashboardView from '@/pages/admin/DashboardView.vue'
import { PERMISSIONS } from './permissions'

export const adminCoreRoutes: RouteRecordRaw[] = [
  {
    path: '/admin/dashboard',
    name: 'admin-dashboard',
    component: DashboardView,
    meta: {
      requiresAuth: true,
      permissions: [PERMISSIONS.courseAudit, PERMISSIONS.statsAll],
    },
  },
  {
    path: '/admin/course-audits',
    name: 'admin-course-audits',
    component: CourseAuditListView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseAudit] },
  },
]
