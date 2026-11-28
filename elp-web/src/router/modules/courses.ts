import type { RouteRecordRaw } from 'vue-router'

import CourseCenterView from '@/pages/courses/CourseCenterView.vue'
import CourseDetailView from '@/pages/courses/CourseDetailView.vue'

import { PERMISSIONS } from './permissions'

export const coursesRoutes: RouteRecordRaw[] = [
  {
    path: '/courses',
    name: 'course-center',
    component: CourseCenterView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseLearn] },
  },
  {
    path: '/courses/:courseId',
    name: 'course-detail',
    component: CourseDetailView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseLearn] },
  },
]
