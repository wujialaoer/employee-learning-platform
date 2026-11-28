<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import { logout } from '@/api/session/logout'
import { PERMISSIONS } from '@/router/modules/permissions'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

interface NavItem {
  path: string
  label: string
  visible: boolean
}

/** 与路由元数据同一份权限代码（permissions.ts），按权限并集决定导航可见性。 */
const navItems = computed<NavItem[]>(() =>
  [
    {
      path: '/employee/dashboard',
      label: '学习工作台',
      visible: userStore.hasPermission(PERMISSIONS.courseLearn),
    },
    {
      path: '/courses',
      label: '课程中心',
      visible: userStore.hasPermission(PERMISSIONS.courseLearn),
    },
    {
      path: '/my-learning',
      label: '我的学习',
      visible: userStore.hasPermission(PERMISSIONS.courseLearn),
    },
    {
      path: '/quizzes',
      label: '测验中心',
      visible: userStore.hasPermission(PERMISSIONS.quizTake),
    },
    {
      path: '/lecturer/dashboard',
      label: '讲师工作台',
      visible: userStore.hasAnyPermission([PERMISSIONS.courseManageOwn, PERMISSIONS.courseManageAll]),
    },
    {
      path: '/admin/users',
      label: '用户管理',
      visible: userStore.hasPermission(PERMISSIONS.userManage),
    },
  ].filter((item) => item.visible),
)

const displayName = computed(() => userStore.user?.displayName || userStore.user?.username || '')

function isActive(path: string): boolean {
  return route.path === path || route.path.startsWith(`${path}/`)
}

async function handleLogout(): Promise<void> {
  try {
    await logout()
  } catch {
    // 服务端会话可能已失效：无论成败都清理本地状态并回登录页。
  }
  userStore.clearSession()
  await router.replace(loginLocation(''))
}
</script>

<template>
  <el-container class="app-shell">
    <el-header class="app-header" height="60px">
      <div class="header-inner">
        <div class="brand-row">
          <RouterLink class="brand" to="/">
            <span class="brand-mark" aria-hidden="true">学</span>
            <span class="brand-name">企业员工学习平台</span>
          </RouterLink>
          <el-tag type="info" size="small">P1 候选版</el-tag>
        </div>
        <nav v-if="userStore.isAuthenticated" class="header-nav" aria-label="主导航">
          <RouterLink
            v-for="item in navItems"
            :key="item.path"
            :to="item.path"
            class="nav-link"
            :class="{ active: isActive(item.path) }"
            :aria-current="isActive(item.path) ? 'page' : undefined"
          >
            {{ item.label }}
          </RouterLink>
        </nav>
        <div class="header-actions">
          <template v-if="userStore.isAuthenticated">
            <RouterLink class="user-link" to="/profile">{{ displayName }}</RouterLink>
            <el-button size="small" text @click="handleLogout">退出登录</el-button>
          </template>
          <RouterLink v-else class="user-link" to="/login">登录</RouterLink>
        </div>
      </div>
    </el-header>
    <el-main class="app-main">
      <router-view />
    </el-main>
    <el-footer class="app-footer" height="auto">
      <p>企业员工学习平台 · 仅限企业内部使用</p>
      <p class="muted">课程内容与学习记录由企业统一管理</p>
    </el-footer>
    <el-backtop :right="28" :bottom="28" />
  </el-container>
</template>
