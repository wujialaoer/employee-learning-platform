import type { RouteRecordRaw } from 'vue-router'

import ReviewsView from '@/pages/lecturer/ReviewsView.vue'

import { PERMISSIONS } from './permissions'

export const lecturerReviewRoutes: RouteRecordRaw[] = [
  {
    path: '/lecturer/reviews',
    name: 'lecturer-reviews',
    component: ReviewsView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseReplyOwn] },
  },
]
