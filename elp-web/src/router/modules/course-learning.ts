import type { RouteRecordRaw } from 'vue-router'

import CourseLearnView from '@/pages/courses/CourseLearnView.vue'
import { PERMISSIONS } from './permissions'

export const courseLearningRoutes: RouteRecordRaw[] = [
  {
    path: '/courses/:courseId/learn',
    name: 'course-learning',
    component: CourseLearnView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseLearn] },
  },
]
