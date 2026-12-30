import type { RouteRecordRaw } from 'vue-router'

import { PERMISSIONS } from './permissions'

export const adminCourseRoutes: RouteRecordRaw[] = [
  {
    path: '/admin/courses/:courseId/audit',
    name: 'admin-course-audit',
    component: () => import('@/pages/admin/CourseAuditView.vue'),
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseAudit] },
  },
  {
    path: '/admin/courses',
    name: 'admin-courses',
    component: () => import('@/pages/admin/AllCoursesView.vue'),
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseManageAll] },
  },
  {
    path: '/admin/categories',
    name: 'admin-categories',
    component: () => import('@/pages/admin/CategoriesView.vue'),
    meta: { requiresAuth: true, permissions: [PERMISSIONS.categoryManage] },
  },
]
