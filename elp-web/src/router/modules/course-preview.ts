import type { RouteRecordRaw } from 'vue-router'

import { PERMISSIONS } from './permissions'

export const coursePreviewRoutes: RouteRecordRaw[] = [
  {
    path: '/lecturer/courses/:courseId/preview',
    name: 'lecturer-course-preview',
    component: () => import('@/pages/lecturer/CoursePreviewView.vue'),
    meta: {
      requiresAuth: true,
      permissions: [PERMISSIONS.courseManageOwn, PERMISSIONS.courseManageAll],
    },
  },
]
