import type { RouteRecordRaw } from 'vue-router'

import { PERMISSIONS } from './permissions'

export const courseLearningRoutes: RouteRecordRaw[] = [
  {
    path: '/courses/:courseId/learn',
    name: 'course-learning',
    component: () => import('@/pages/courses/CourseLearnView.vue'),
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseLearn] },
  },
]
