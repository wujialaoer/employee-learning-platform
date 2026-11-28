import type { RouteRecordRaw } from 'vue-router'

import ProfileView from '@/pages/ProfileView.vue'

import { PERMISSIONS } from './permissions'

export const profileRoutes: RouteRecordRaw[] = [
  {
    path: '/profile',
    name: 'profile',
    component: ProfileView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.profileSelf] },
  },
]
