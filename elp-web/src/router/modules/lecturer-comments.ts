import type { RouteRecordRaw } from 'vue-router'

import CommentsView from '@/pages/lecturer/CommentsView.vue'

import { PERMISSIONS } from './permissions'

export const lecturerCommentRoutes: RouteRecordRaw[] = [
  {
    path: '/lecturer/comments',
    name: 'lecturer-comments',
    component: CommentsView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.courseReplyOwn] },
  },
]
