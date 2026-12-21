<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { loginLocation } from '@/api/auth/redirect'
import {
  clearAuthMemory,
  describeAuthError,
  isSessionLost,
  toUserSummary,
} from '@/api/auth/auth'
import {
  fetchCurrentProfile,
  updateDisplayName,
} from '@/api/profile/profile'
import type {
  CurrentProfileData,
  UpdateDisplayNamePayload,
} from '@/api/profile/types'
import { clearUserScopedBrowserState, logout } from '@/api/session/logout'
import ChangePasswordForm from '@/components/auth/ChangePasswordForm.vue'
import ProfileForm from '@/components/profile/ProfileForm.vue'
import { permissionLabel } from '@/router/modules/permissions'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const userStore = useUserStore()

const profile = ref<CurrentProfileData | null>(null)
const draftDisplayName = ref('')
const loading = ref(false)
const submitting = ref(false)
const loggingOut = ref(false)
const loadError = ref('')
const saveError = ref('')
const versionConflict = ref(false)
const statusText = ref('正在加载个人资料……')
let profileRequestGeneration = 0

const accountDisplayName = computed(
  () => profile.value?.displayName || userStore.user?.displayName || '未命名用户',
)
const accountUsername = computed(
  () => profile.value?.username || userStore.user?.username || '—',
)
const avatarInitial = computed(() =>
  Array.from(accountDisplayName.value.trim())[0]?.toUpperCase() ?? '用',
)
const roleNames = computed(() =>
  (profile.value?.roles ?? userStore.user?.roles ?? [])
    .map((role) => role.name)
    .join('、'),
)
const roleCount = computed(
  () => profile.value?.roles.length ?? userStore.user?.roles.length ?? 0,
)
const permissionCount = computed(
  () => profile.value?.permissions.length ?? userStore.permissions.length,
)

const canSubmit = computed(() => userStore.isAuthenticated && profile.value !== null)

function formatDateTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(date)
}

function clearLocalSession(): void {
  profileRequestGeneration += 1
  clearAuthMemory()
  userStore.clearSession()
  clearUserScopedBrowserState()
  profile.value = null
  draftDisplayName.value = ''
}

async function goToLogin(): Promise<void> {
  await router.replace(loginLocation('/profile'))
}

function goWorkbench(): void {
  void router.push(profile.value?.homePath || userStore.homePath)
}

async function loadProfile(preserveDraft = false): Promise<void> {
  if (loading.value) return
  const requestGeneration = ++profileRequestGeneration
  const sessionGeneration = userStore.sessionGeneration
  const sessionUserId = userStore.user?.id
  loading.value = true
  loadError.value = ''
  saveError.value = ''
  versionConflict.value = false
  statusText.value = '正在加载个人资料……'

  try {
    const data = await fetchCurrentProfile()
    if (
      requestGeneration !== profileRequestGeneration ||
      sessionGeneration !== userStore.sessionGeneration ||
      (sessionUserId !== undefined && userStore.user?.id !== sessionUserId)
    ) {
      return
    }
    const user = toUserSummary(data, data.homePath)
    userStore.setSession({
      user: { ...user, status: data.status },
      csrfToken: data.csrfToken,
      sessionExpiresAt: data.sessionExpiresAt,
    })
    profile.value = data
    if (!preserveDraft) draftDisplayName.value = data.displayName
    statusText.value = preserveDraft
      ? '已加载最新资料，请确认是否保留当前草稿后再次提交。'
      : '个人资料已加载。'
  } catch (error) {
    if (isSessionLost(error)) {
      clearLocalSession()
      statusText.value = '登录状态已失效，请重新登录。'
      await goToLogin()
      return
    }
    if (
      requestGeneration !== profileRequestGeneration ||
      sessionGeneration !== userStore.sessionGeneration
    ) {
      return
    }
    loadError.value = describeAuthError(error).message
    statusText.value = '个人资料加载失败，请重试。'
  } finally {
    if (requestGeneration === profileRequestGeneration) loading.value = false
  }
}

async function handleSave(payload: UpdateDisplayNamePayload): Promise<void> {
  if (!profile.value || submitting.value) return
  const sessionGeneration = userStore.sessionGeneration
  submitting.value = true
  saveError.value = ''
  versionConflict.value = false
  statusText.value = '正在保存显示名称，请稍候……'

  try {
    const updated = await updateDisplayName(payload)
    if (sessionGeneration !== userStore.sessionGeneration) return
    const previous = profile.value
    profile.value = {
      ...previous,
      ...updated,
      csrfToken: previous.csrfToken,
      sessionExpiresAt: previous.sessionExpiresAt,
      homePath: previous.homePath,
    }
    draftDisplayName.value = updated.displayName
    const currentUser = userStore.user
    if (currentUser) {
      userStore.setSession({
        user: {
          ...toUserSummary(updated, currentUser.homePath),
          status: updated.status,
          homePath: currentUser.homePath,
        },
        csrfToken: userStore.csrfToken,
        sessionExpiresAt: userStore.sessionExpiresAt,
      })
    }
    statusText.value = '显示名称已保存。'
  } catch (error) {
    if (isSessionLost(error)) {
      clearLocalSession()
      statusText.value = '登录状态已失效，请重新登录。'
      await goToLogin()
      return
    }
    if (sessionGeneration !== userStore.sessionGeneration) return
    const display = describeAuthError(error)
    saveError.value = display.message
    if (display.code === 'VERSION_CONFLICT') {
      versionConflict.value = true
      statusText.value = '数据已被他人修改，请重新加载最新资料后再提交。'
    } else {
      statusText.value = '显示名称保存失败，请根据提示重试。'
    }
  } finally {
    submitting.value = false
  }
}

function handlePasswordSuccess(): void {
  if (profile.value) profile.value.mustChangePassword = false
  statusText.value = '密码修改成功，当前会话继续有效，其他设备需要重新登录。'
}

async function handleLogout(): Promise<void> {
  if (loggingOut.value) return
  loggingOut.value = true
  loadError.value = ''
  saveError.value = ''
  statusText.value = '正在退出登录……'

  try {
    await logout()
  } catch (error) {
    if (!isSessionLost(error)) {
      statusText.value = '退出登录失败，请稍后重试。'
      saveError.value = describeAuthError(error).message
      loggingOut.value = false
      return
    }
  }

  clearLocalSession()
  statusText.value = '已退出登录。'
  loggingOut.value = false
  await router.replace({ path: '/login', query: { reason: 'logout' } })
}

onBeforeUnmount(() => {
  profileRequestGeneration += 1
})

onMounted(() => {
  void loadProfile()
})
</script>

<template>
  <main class="page-stack profile-page">
    <header class="page-heading profile-heading">
      <div class="page-heading-copy profile-identity">
        <span class="profile-avatar" aria-hidden="true">{{ avatarInitial }}</span>
        <div>
          <h1 id="profile-page-title">个人中心</h1>
          <p class="heading-description">
            账号 {{ accountUsername }} · {{ roleNames || '暂无角色' }} · 角色与账号由管理员维护
          </p>
        </div>
      </div>
      <div class="page-actions">
        <el-button @click="goWorkbench">返回工作台</el-button>
        <el-button
          type="danger"
          plain
          :loading="loggingOut"
          :disabled="loading || submitting"
          @click="handleLogout"
        >
          退出登录
        </el-button>
      </div>
    </header>

    <p class="page-status" role="status" aria-live="polite">{{ statusText }}</p>
    <el-alert
      v-if="loadError"
      type="error"
      :closable="false"
      show-icon
      title="个人资料加载失败"
      :description="loadError"
    >
      <el-button type="primary" plain :loading="loading" @click="loadProfile(false)">重新加载</el-button>
    </el-alert>
    <el-alert
      v-if="saveError"
      type="error"
      :closable="false"
      show-icon
      title="操作失败"
      :description="saveError"
    />

    <el-skeleton v-if="loading && !profile" :rows="6" animated />

    <div v-else-if="profile" class="ui-stack profile-stack">
      <section class="ui-card" aria-labelledby="account-overview-title">
        <div class="ui-card-h">
          <h2 id="account-overview-title">账号概览</h2>
          <span class="ui-meta">数据由服务端实时返回</span>
        </div>
        <div class="ui-card-b">
          <div class="ui-metrics overview-metrics">
            <div class="ui-metric">
              <div class="ui-lb">角色数量</div>
              <div class="ui-vl">{{ roleCount }}</div>
              <div class="ui-sb">{{ roleNames || '暂无角色' }}</div>
            </div>
            <div class="ui-metric">
              <div class="ui-lb">权限数量</div>
              <div class="ui-vl">{{ permissionCount }}</div>
              <div class="ui-sb">按角色权限并集计算</div>
            </div>
            <div class="ui-metric">
              <div class="ui-lb">账号状态</div>
              <div class="ui-vl">{{ profile.status === 'ENABLED' ? '启用' : '停用' }}</div>
              <div class="ui-sb">停用后无法登录</div>
            </div>
            <div class="ui-metric">
              <div class="ui-lb">创建时间</div>
              <div class="ui-vl created-at">{{ formatDateTime(profile.createdAt) }}</div>
              <div class="ui-sb">北京时间（UTC+8）</div>
            </div>
          </div>
        </div>
      </section>

      <section class="ui-card" aria-labelledby="profile-account-title">
        <div class="ui-card-h">
          <h2 id="profile-account-title">账号资料</h2>
          <span class="ui-meta">账号、角色和权限由服务端统一管理</span>
        </div>
        <div class="ui-card-b">
          <dl class="ui-desc two profile-facts">
            <dt>账号</dt>
            <dd>{{ profile.username }}</dd>
            <dt>状态</dt>
            <dd>
              <span class="ui-pill" :class="profile.status === 'ENABLED' ? 'ok' : 'err'">
                {{ profile.status === 'ENABLED' ? '启用' : '停用' }}
              </span>
            </dd>
            <dt>角色</dt>
            <dd>{{ roleNames || '暂无角色' }}</dd>
            <dt>强制改密</dt>
            <dd>{{ profile.mustChangePassword ? '是' : '否' }}</dd>
            <dt>权限</dt>
            <dd class="permission-tags">
              <span
                v-for="permission in profile.permissions"
                :key="permission"
                class="ui-pill"
              >
                {{ permissionLabel(permission) }}
              </span>
            </dd>
            <dt>会话到期</dt>
            <dd>{{ formatDateTime(profile.sessionExpiresAt) }}</dd>
            <dt>创建时间</dt>
            <dd>{{ formatDateTime(profile.createdAt) }}</dd>
          </dl>
        </div>
      </section>

      <section class="ui-card" aria-labelledby="profile-name-title">
        <div class="ui-card-h">
          <h2 id="profile-name-title">显示名称</h2>
          <span class="ui-meta">
            {{ versionConflict ? '版本冲突：页面保留当前草稿' : '仅显示名称可自助修改' }}
          </span>
        </div>
        <div class="ui-card-b profile-form-body">
          <ProfileForm
            v-model="draftDisplayName"
            :version="profile.version"
            :submitting="submitting"
            :disabled="!canSubmit"
            :latest-display-name="profile.displayName"
            @submit="handleSave"
          />
          <div v-if="versionConflict" class="conflict-actions">
            <el-button type="warning" plain :loading="loading" @click="loadProfile(true)">
              重新加载最新资料
            </el-button>
            <span>不会自动覆盖当前草稿，也不会自动重试保存。</span>
          </div>
        </div>
      </section>

      <section class="ui-card" aria-label="修改密码">
        <div class="ui-card-h">
          <h2>修改密码</h2>
          <span class="ui-meta">修改后其他会话失效</span>
        </div>
        <div class="ui-card-b profile-password-body">
          <ChangePasswordForm
            :forced="profile.mustChangePassword"
            :can-submit="canSubmit"
            @success="handlePasswordSuccess"
            @session-invalid="goToLogin"
          />
        </div>
      </section>
    </div>
  </main>
</template>

<style scoped>
.profile-page {
  min-width: 0;
}

.profile-heading {
  align-items: center;
}

.profile-identity {
  display: flex;
  align-items: center;
  gap: 14px;
}

.profile-avatar {
  display: grid;
  flex: 0 0 auto;
  width: 52px;
  height: 52px;
  place-items: center;
  border-radius: 50%;
  background: var(--elp-primary-soft);
  color: var(--elp-primary);
  font-size: 20px;
  font-weight: 600;
  line-height: 1;
}

.heading-description {
  margin: 6px 0 0;
  color: var(--elp-muted);
  font-size: 13px;
  line-height: 1.6;
}

.profile-stack {
  width: min(960px, 100%);
}

.overview-metrics {
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin-bottom: 0;
}

.overview-metrics .created-at {
  font-size: 18px;
}

.profile-facts dd {
  min-width: 0;
}

.permission-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.profile-form-body :deep(.el-form) {
  max-width: 520px;
}

.profile-password-body :deep(.auth-form > h2) {
  display: none;
}

.profile-password-body :deep(.auth-form) {
  max-width: 520px;
}

.conflict-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-top: 12px;
  color: var(--elp-muted);
  font-size: 12px;
}

.profile-page :deep(.el-alert) {
  margin: 0;
}

@media (max-width: 900px) {
  .overview-metrics {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .profile-heading {
    align-items: stretch;
    flex-direction: column;
  }

  .overview-metrics {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
