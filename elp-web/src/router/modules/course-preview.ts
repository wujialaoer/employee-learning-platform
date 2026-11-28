import type { RouteRecordRaw } from 'vue-router'

import CoursePreviewView from '@/pages/lecturer/CoursePreviewView.vue'

import { PERMISSIONS } from './permissions'

export const coursePreviewRoutes: RouteRecordRaw[] = [
  {
    path: '/lecturer/courses/:courseId/preview',
    name: 'lecturer-course-preview',
    component: CoursePreviewView,
    meta: {
      requiresAuth: true,
      permissions: [PERMISSIONS.courseManageOwn, PERMISSIONS.courseManageAll],
    },
  },
]
