import type { RouteRecordRaw } from 'vue-router'

import CoursesView from '@/pages/lecturer/CoursesView.vue'
import CourseEditView from '@/pages/lecturer/CourseEditView.vue'
import DashboardView from '@/pages/lecturer/DashboardView.vue'

import { PERMISSIONS } from './permissions'

export const lecturerRoutes: RouteRecordRaw[] = [
  {
    path: '/lecturer/dashboard',
    name: 'lecturer-dashboard',
    component: DashboardView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseManageOwn] },
  },
  {
    path: '/lecturer/courses',
    name: 'lecturer-courses',
    component: CoursesView,
    meta: {
      requiresAuth: true,
      permissions: [PERMISSIONS.courseManageOwn, PERMISSIONS.courseManageAll],
    },
  },
  {
    path: '/lecturer/courses/new',
    name: 'lecturer-course-create',
    component: CourseEditView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseCreate] },
  },
  {
    path: '/lecturer/courses/:courseId/edit',
    name: 'lecturer-course-edit',
    component: CourseEditView,
    meta: {
      requiresAuth: true,
      permissions: [PERMISSIONS.courseManageOwn, PERMISSIONS.courseManageAll],
    },
  },
]
