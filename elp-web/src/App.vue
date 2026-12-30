<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { isSessionLost } from '@/api/auth/auth'
import { logout } from '@/api/session/logout'
import { PERMISSIONS } from '@/router/modules/permissions'
import { useUserStore } from '@/stores/user'

interface NavItem {
  path: string
  label: string
}

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()
const loggingOut = ref(false)
const accountMenuOpen = ref(false)

watch(
  () => route.path,
  () => {
    accountMenuOpen.value = false
  },
)

const isLoginPage = computed(() => route.name === 'login')
const isFocusPage = computed(
  () => route.path.endsWith('/learn') || route.path.endsWith('/preview'),
)
const displayName = computed(
  () => userStore.user?.displayName || userStore.user?.username || '',
)
const displayInitial = computed(() => displayName.value.trim().slice(0, 1).toUpperCase() || '学')
const roleNames = computed(() => userStore.user?.roles.map((role) => role.name) ?? [])
const brandTarget = computed(() =>
  userStore.isAuthenticated ? userStore.homePath : '/login',
)
const roleLabel = computed(() => {
  if (route.path.startsWith('/admin')) return '管理员工作台'
  if (route.path.startsWith('/lecturer')) return '讲师工作台'
  if (userStore.isAuthenticated) return '学员工作台'
  return '公开页面'
})
const pageTitle = computed(() => {
  const titles: Record<string, string> = {
    scaffold: '首页',
    login: '登录',
    'change-password': '修改密码',
    forbidden: '无权限',
    'not-found': '页面不存在',
    'network-error': '网络异常',
    'employee-dashboard': '学习工作台',
    'course-center': '课程中心',
    'course-detail': '课程详情',
    'course-learning': '课程学习',
    'my-learning': '我的学习',
    'lecturer-dashboard': '教学工作台',
    'lecturer-courses': '我的课程',
    'lecturer-course-create': '新建课程',
    'lecturer-course-edit': '课程编辑',
    'lecturer-course-preview': '课程预览',
    'lecturer-comments': '评价与回复管理',
    'lecturer-statistics': '课程统计',
    'admin-dashboard': '平台工作台',
    'admin-course-audits': '课程审核',
    'admin-course-audit': '审核详情',
    'admin-courses': '全部课程',
    'admin-categories': '分类管理',
    'admin-comments': '评价管理',
    'admin-statistics': '学习统计',
  }
  return titles[String(route.name)] || '企业员工学习平台'
})

const learnerNav = computed<NavItem[]>(() =>
  [
    { path: '/employee/dashboard', label: '学习工作台' },
    { path: '/courses', label: '课程中心' },
    { path: '/my-learning', label: '我的学习' },
  ].filter(() => userStore.hasPermission(PERMISSIONS.courseLearn)),
)

const lecturerNav = computed<NavItem[]>(() =>
  [
    { path: '/lecturer/dashboard', label: '教学工作台' },
    { path: '/lecturer/courses', label: '我的课程' },
    { path: '/lecturer/comments', label: '评价管理' },
    { path: '/lecturer/statistics', label: '课程统计' },
  ].filter((item) => {
    if (item.path === '/lecturer/dashboard') {
      return userStore.hasPermission(PERMISSIONS.courseManageOwn)
    }
    if (item.path === '/lecturer/courses') {
      return userStore.hasAnyPermission([
        PERMISSIONS.courseManageOwn,
        PERMISSIONS.courseManageAll,
      ])
    }
    if (item.path === '/lecturer/comments') {
      return userStore.hasPermission(PERMISSIONS.courseReplyOwn)
    }
    if (item.path === '/lecturer/statistics') {
      return userStore.hasPermission(PERMISSIONS.statsOwnCourses)
    }
    return false
  }),
)

const adminNav = computed<NavItem[]>(() =>
  [
    { path: '/admin/dashboard', label: '平台工作台' },
    { path: '/admin/course-audits', label: '课程审核' },
    { path: '/admin/courses', label: '全部课程' },
    { path: '/admin/categories', label: '分类管理' },
    { path: '/admin/comments', label: '评价管理' },
    { path: '/admin/statistics', label: '学习统计' },
  ].filter((item) => {
    if (item.path === '/admin/dashboard') {
      return userStore.hasAnyPermission([PERMISSIONS.courseAudit, PERMISSIONS.statsAll])
    }
    if (item.path === '/admin/course-audits') {
      return userStore.hasPermission(PERMISSIONS.courseAudit)
    }
    if (item.path === '/admin/courses') {
      return userStore.hasPermission(PERMISSIONS.courseManageAll)
    }
    if (item.path === '/admin/categories') {
      return userStore.hasPermission(PERMISSIONS.categoryManage)
    }
    if (item.path === '/admin/comments') {
      return userStore.hasPermission(PERMISSIONS.reviewModerate)
    }
    if (item.path === '/admin/statistics') {
      return userStore.hasPermission(PERMISSIONS.statsAll)
    }
    return false
  }),
)

function isActive(path: string): boolean {
  return route.path === path || route.path.startsWith(`${path}/`)
}

function navigate(path: string): void {
  if (route.path !== path) void router.push(path)
}

function handleAccountVisibleChange(visible: boolean): void {
  accountMenuOpen.value = visible
}

function handleAccountCommand(command: string): void {
  if (command === 'logout') {
    void handleLogout()
    return
  }
  navigate(command)
}

async function handleLogout(): Promise<void> {
  if (loggingOut.value) return
  loggingOut.value = true
  try {
    await logout()
  } catch (error) {
    if (!isSessionLost(error)) {
      ElMessage.warning('退出登录失败，暂未清理本地状态，请稍后重试。')
      return
    }
  } finally {
    loggingOut.value = false
  }
  userStore.clearSession()
  await router.replace({ path: '/login', query: { reason: 'logout' } })
}
</script>

<template>
  <el-container
    class="app-shell"
    :class="{ 'app-shell--focus': isFocusPage }"
  >
    <el-header class="app-header" height="64px">
      <div class="header-inner">
        <RouterLink class="brand" :to="brandTarget" aria-label="企业员工学习平台首页">
          <span class="brand-mark" aria-hidden="true">学</span>
          <span class="brand-copy">
            <strong>企业员工学习平台</strong>
            <small>ENTERPRISE LEARNING</small>
          </span>
        </RouterLink>

        <nav v-if="userStore.isAuthenticated && !isFocusPage" class="header-nav" aria-label="主导航">
          <RouterLink
            v-for="item in learnerNav"
            :key="item.path"
            :to="item.path"
            class="nav-link"
            :class="{ active: isActive(item.path) }"
            :aria-current="isActive(item.path) ? 'page' : undefined"
          >
            {{ item.label }}
          </RouterLink>

          <RouterLink
            v-for="item in lecturerNav"
            :key="item.path"
            :to="item.path"
            class="nav-link"
            :class="{ active: isActive(item.path) }"
            :aria-current="isActive(item.path) ? 'page' : undefined"
          >
            {{ item.label }}
          </RouterLink>

          <RouterLink
            v-for="item in adminNav"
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
          <el-dropdown
            v-if="userStore.isAuthenticated"
            :key="route.path"
            trigger="click"
            placement="bottom-end"
            @command="handleAccountCommand"
            @visible-change="handleAccountVisibleChange"
          >
            <button
              type="button"
              class="account-trigger"
              aria-label="打开账号菜单"
              aria-haspopup="menu"
              :aria-expanded="accountMenuOpen ? 'true' : 'false'"
            >
              <span class="avatar" aria-hidden="true">{{ displayInitial }}</span>
              <span class="account-copy">
                <strong>{{ displayName }}</strong>
                <small>{{ roleNames.join(' · ') || '企业学员' }}</small>
              </span>
              <span class="chevron" aria-hidden="true">⌄</span>
            </button>
            <template #dropdown>
              <el-dropdown-menu class="account-menu">
                <el-dropdown-item command="/change-password">
                  <span class="menu-item-title">修改密码</span>
                  <span class="menu-item-desc">更新当前账号登录密码</span>
                </el-dropdown-item>
                <el-dropdown-item divided command="logout" :disabled="loggingOut">
                  <span class="menu-item-title menu-item-danger">退出登录</span>
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
          <RouterLink v-else class="header-login" to="/login">登录</RouterLink>
        </div>
      </div>
    </el-header>

    <div class="app-subbar">
      <el-breadcrumb separator="/">
        <el-breadcrumb-item :to="{ path: '/' }">首页</el-breadcrumb-item>
        <el-breadcrumb-item>{{ roleLabel }}</el-breadcrumb-item>
        <el-breadcrumb-item>{{ pageTitle }}</el-breadcrumb-item>
      </el-breadcrumb>
      <span class="app-subbar-note">内部培训 · 权限隔离 · 过程留痕</span>
    </div>

    <div
      class="app-main"
      :class="{ 'app-main--login': isLoginPage, 'app-main--focus': isFocusPage }"
    >
      <router-view />
    </div>

    <el-footer class="app-footer" height="40px">
      <div class="footer-inner">
        <span class="footer-brand"><b>企业员工学习平台</b><span aria-hidden="true">·</span><span>让学习成为持续向前的力量</span></span>
        <span class="footer-meta">仅限企业内部使用 · 权限隔离 · 过程留痕</span>
      </div>
    </el-footer>
    <el-backtop v-if="!isLoginPage" :right="28" :bottom="28" />
  </el-container>
</template>
