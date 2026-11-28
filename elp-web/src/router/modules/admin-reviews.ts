import type { RouteRecordRaw } from 'vue-router'

import ReviewsView from '@/pages/admin/ReviewsView.vue'

import { PERMISSIONS } from './permissions'

export const adminReviewRoutes: RouteRecordRaw[] = [
  {
    path: '/admin/reviews',
    name: 'admin-reviews',
    component: ReviewsView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.reviewModerate] },
  },
]
