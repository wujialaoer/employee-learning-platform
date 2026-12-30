import type { RouteRecordRaw } from 'vue-router'

import { PERMISSIONS } from './permissions'

const CourseEditView = () => import('@/pages/lecturer/CourseEditView.vue')

export const lecturerRoutes: RouteRecordRaw[] = [
  {
    path: '/lecturer/dashboard',
    name: 'lecturer-dashboard',
    component: () => import('@/pages/lecturer/DashboardView.vue'),
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseManageOwn] },
  },
  {
    path: '/lecturer/courses',
    name: 'lecturer-courses',
    component: () => import('@/pages/lecturer/CoursesView.vue'),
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
  {
    path: '/lecturer/comments',
    name: 'lecturer-comments',
    component: () => import('@/pages/lecturer/CommentsView.vue'),
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseReplyOwn] },
  },
]
