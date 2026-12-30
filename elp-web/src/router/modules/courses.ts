import type { RouteRecordRaw } from 'vue-router'

import { PERMISSIONS } from './permissions'

export const coursesRoutes: RouteRecordRaw[] = [
  {
    path: '/courses',
    name: 'course-center',
    component: () => import('@/pages/courses/CourseCenterView.vue'),
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseLearn] },
  },
  {
    path: '/courses/:courseId',
    name: 'course-detail',
    component: () => import('@/pages/courses/CourseDetailView.vue'),
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseLearn] },
  },
]
