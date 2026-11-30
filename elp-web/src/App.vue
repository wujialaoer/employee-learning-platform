<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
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
const search = reactive({ keyword: '' })
const loggingOut = ref(false)
const lecturerMenuOpen = ref(false)
const adminMenuOpen = ref(false)
const accountMenuOpen = ref(false)

watch(
  () => route.path,
  () => {
    lecturerMenuOpen.value = false
    adminMenuOpen.value = false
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
    'quiz-center': '测验中心',
    'quiz-attempt': '在线答题',
    profile: '个人中心',
    'lecturer-dashboard': '教学工作台',
    'lecturer-courses': '我的课程',
    'lecturer-course-create': '新建课程',
    'lecturer-course-edit': '课程编辑',
    'lecturer-course-preview': '课程预览',
    'lecturer-comments': '评论回复',
    'lecturer-statistics': '教学统计',
    'admin-dashboard': '平台工作台',
    'admin-course-audits': '课程审核',
    'admin-course-audit': '审核详情',
    'admin-courses': '全部课程',
    'admin-categories': '分类管理',
    'admin-comments': '评论管理',
    'admin-statistics': '学习统计',
    'admin-users': '用户管理',
  }
  return titles[String(route.name)] || '企业员工学习平台'
})

const learnerNav = computed<NavItem[]>(() =>
  [
    { path: '/employee/dashboard', label: '学习工作台' },
    { path: '/courses', label: '课程中心' },
    { path: '/my-learning', label: '我的学习' },
    { path: '/quizzes', label: '测验中心' },
  ].filter((item) => {
    if (item.path === '/quizzes') return userStore.hasPermission(PERMISSIONS.quizTake)
    return userStore.hasPermission(PERMISSIONS.courseLearn)
  }),
)

const lecturerNav = computed<NavItem[]>(() =>
  [
    { path: '/lecturer/dashboard', label: '教学工作台' },
    { path: '/lecturer/courses', label: '我的课程' },
    { path: '/lecturer/comments', label: '课程评论' },
    { path: '/lecturer/statistics', label: '教学统计' },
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
    { path: '/admin/comments', label: '评论管理' },
    { path: '/admin/statistics', label: '学习统计' },
    { path: '/admin/users', label: '用户管理' },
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
    if (item.path === '/admin/users') {
      return userStore.hasPermission(PERMISSIONS.userManage)
    }
    return false
  }),
)

const notificationItems = computed<NavItem[]>(() => {
  const items: NavItem[] = []
  if (userStore.hasPermission(PERMISSIONS.courseAudit)) {
    items.push({ path: '/admin/course-audits', label: '课程审核' })
  }
  if (userStore.hasPermission(PERMISSIONS.reviewModerate)) {
    items.push({ path: '/admin/comments', label: '评论处置' })
  }
  if (userStore.hasPermission(PERMISSIONS.courseReplyOwn)) {
    items.push({ path: '/lecturer/comments', label: '评论回复' })
  }
  if (userStore.hasPermission(PERMISSIONS.quizTake)) {
    items.push({ path: '/quizzes', label: '测验中心' })
  }
  if (userStore.hasPermission(PERMISSIONS.courseLearn)) {
    items.push({ path: '/my-learning', label: '我的学习' })
  }
  return items
})

function isActive(path: string): boolean {
  return route.path === path || route.path.startsWith(`${path}/`)
}

function isGroupActive(items: NavItem[]): boolean {
  return items.some((item) => isActive(item.path))
}

function navigate(path: string): void {
  if (route.path !== path) void router.push(path)
}

function handleLecturerVisibleChange(visible: boolean): void {
  lecturerMenuOpen.value = visible
}

function handleAdminVisibleChange(visible: boolean): void {
  adminMenuOpen.value = visible
}

function handleAccountVisibleChange(visible: boolean): void {
  accountMenuOpen.value = visible
}

function submitSearch(): void {
  const keyword = search.keyword.trim()
  void router.push({
    path: '/courses',
    query: keyword ? { keyword } : {},
  })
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
          <span class="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 32 32" fill="none">
              <path d="M7 8.5c3.2-.8 5.8-.4 8 1.2v14c-2.2-1.6-4.8-2-8-1.2v-14Z" fill="currentColor" opacity=".95" />
              <path d="M25 8.5c-3.2-.8-5.8-.4-8 1.2v14c2.2-1.6 4.8-2 8-1.2v-14Z" fill="currentColor" opacity=".72" />
              <path d="M15 10.5v13" stroke="#fff" stroke-width="1.4" stroke-linecap="round" />
            </svg>
          </span>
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

          <el-dropdown
            v-if="lecturerNav.length"
            :key="`lecturer-${route.path}`"
            trigger="click"
            placement="bottom-start"
            @command="navigate"
            @visible-change="handleLecturerVisibleChange"
          >
            <button
              type="button"
              class="nav-link nav-dropdown-trigger"
              :class="{ active: isGroupActive(lecturerNav) }"
              :aria-current="isGroupActive(lecturerNav) ? 'page' : undefined"
              aria-haspopup="menu"
              :aria-expanded="lecturerMenuOpen ? 'true' : 'false'"
            >
              教学管理
              <span class="chevron" aria-hidden="true">⌄</span>
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item
                  v-for="item in lecturerNav"
                  :key="item.path"
                  :command="item.path"
                  :class="{ 'is-selected': isActive(item.path) }"
                >
                  {{ item.label }}
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>

          <el-dropdown
            v-if="adminNav.length"
            :key="`admin-${route.path}`"
            trigger="click"
            placement="bottom-start"
            @command="navigate"
            @visible-change="handleAdminVisibleChange"
          >
            <button
              type="button"
              class="nav-link nav-dropdown-trigger"
              :class="{ active: isGroupActive(adminNav) }"
              :aria-current="isGroupActive(adminNav) ? 'page' : undefined"
              aria-haspopup="menu"
              :aria-expanded="adminMenuOpen ? 'true' : 'false'"
            >
              平台管理
              <span class="chevron" aria-hidden="true">⌄</span>
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item
                  v-for="item in adminNav"
                  :key="item.path"
                  :command="item.path"
                  :class="{ 'is-selected': isActive(item.path) }"
                >
                  {{ item.label }}
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </nav>

        <div class="header-actions">
          <form
            v-if="userStore.isAuthenticated && userStore.hasPermission(PERMISSIONS.courseLearn) && !isFocusPage"
            class="header-search"
            role="search"
            @submit.prevent="submitSearch"
          >
            <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <circle cx="11" cy="11" r="6.5" stroke="currentColor" stroke-width="1.8" />
              <path d="m16 16 4 4" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" />
            </svg>
            <label class="sr-only" for="global-course-search">搜索课程</label>
            <input
              id="global-course-search"
              v-model="search.keyword"
              name="keyword"
              type="search"
              placeholder="搜索课程"
              autocomplete="off"
            />
          </form>

          <el-dropdown
            v-if="userStore.isAuthenticated && notificationItems.length"
            trigger="click"
            placement="bottom-end"
            @command="navigate"
          >
            <button type="button" class="header-icon-button" aria-label="待办与通知" aria-haspopup="menu">
              <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item
                  v-for="item in notificationItems"
                  :key="item.path"
                  :command="item.path"
                >
                  {{ item.label }}
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>

          <RouterLink
            v-if="userStore.hasPermission(PERMISSIONS.courseAudit)"
            class="header-approval"
            to="/admin/course-audits"
          >
            待办审批
          </RouterLink>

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
                <el-dropdown-item command="/profile">
                  <span class="menu-item-title">进入个人中心</span>
                  <span class="menu-item-desc">查看资料与账号安全</span>
                </el-dropdown-item>
                <el-dropdown-item command="/change-password">
                  <span class="menu-item-title">修改密码</span>
                  <span class="menu-item-desc">更新当前账号登录密码</span>
                </el-dropdown-item>
                <el-dropdown-item divided command="logout" :disabled="loggingOut">
                  <span class="menu-item-title menu-item-danger">退出账号</span>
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
        <span class="footer-brand"><b>企业员工学习平台</b><span>让学习成为持续向前的力量</span></span>
        <span class="footer-meta">仅限企业内部使用 · 数据安全 · 合规可追溯</span>
        <span class="footer-version">版本 V2.5</span>
      </div>
    </el-footer>
    <el-backtop v-if="!isLoginPage" :right="28" :bottom="28" />
  </el-container>
</template>
