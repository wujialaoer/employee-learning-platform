import type { RouteRecordRaw } from 'vue-router'

import UsersView from '@/pages/admin/UsersView.vue'

import { PERMISSIONS } from './permissions'

export const adminUserRoutes: RouteRecordRaw[] = [
  {
    path: '/admin/users',
    name: 'admin-users',
    component: UsersView,
    meta: { requiresAuth: true, permissions: [PERMISSIONS.userManage] },
  },
]
