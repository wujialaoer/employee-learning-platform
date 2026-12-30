import type { RouteRecordRaw } from 'vue-router'

import { PERMISSIONS } from './permissions'

export const adminCoreRoutes: RouteRecordRaw[] = [
  {
    path: '/admin/dashboard',
    name: 'admin-dashboard',
    component: () => import('@/pages/admin/DashboardView.vue'),
    meta: {
      requiresAuth: true,
      permissions: [PERMISSIONS.courseAudit, PERMISSIONS.statsAll],
    },
  },
  {
    path: '/admin/course-audits',
    name: 'admin-course-audits',
    component: () => import('@/pages/admin/CourseAuditListView.vue'),
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseAudit] },
  },
  {
    path: '/admin/comments',
    name: 'admin-comments',
    component: () => import('@/pages/admin/CommentsView.vue'),
    meta: { requiresAuth: true, permissions: [PERMISSIONS.reviewModerate] },
  },
]
