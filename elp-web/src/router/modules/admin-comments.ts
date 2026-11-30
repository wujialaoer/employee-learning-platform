import type { RouteRecordRaw } from 'vue-router'

import CommentsView from '@/pages/admin/CommentsView.vue'

import { PERMISSIONS } from './permissions'

export const adminCommentRoutes: RouteRecordRaw[] = [
  {
    path: '/admin/comments',
    name: 'admin-comments',
    component: CommentsView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.reviewModerate] },
  },
]
