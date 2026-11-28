import type { RouteRecordRaw } from 'vue-router'

import AllCoursesView from '@/pages/admin/AllCoursesView.vue'
import CategoriesView from '@/pages/admin/CategoriesView.vue'
import CourseAuditView from '@/pages/admin/CourseAuditView.vue'
import { PERMISSIONS } from './permissions'

export const adminCourseRoutes: RouteRecordRaw[] = [
  {
    path: '/admin/courses/:courseId/audit',
    name: 'admin-course-audit',
    component: CourseAuditView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseAudit] },
  },
  {
    path: '/admin/courses',
    name: 'admin-courses',
    component: AllCoursesView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseManageAll] },
  },
  {
    path: '/admin/categories',
    name: 'admin-categories',
    component: CategoriesView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.categoryManage] },
  },
]
