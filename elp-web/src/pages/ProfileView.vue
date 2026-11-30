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
const permissionText = computed(() =>
  (profile.value?.permissions ?? userStore.permissions)
    .map(permissionLabel)
    .join('、') || '暂无权限',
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
        <span class="avatar" aria-hidden="true">{{ avatarInitial }}</span>
        <div>
          <h1 id="profile-page-title">个人中心</h1>
          <p class="heading-description">
            {{ accountDisplayName }} · {{ accountUsername }}。管理账号资料与安全设置，查看当前会话和角色权限。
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
      class="spacer"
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
      class="spacer"
      type="error"
      :closable="false"
      show-icon
      title="操作失败"
      :description="saveError"
    />

    <el-skeleton v-if="loading && !profile" :rows="6" animated />

    <div v-else-if="profile" class="profile-sections">
      <section class="overview-card surface-panel" aria-labelledby="account-overview-title">
        <div class="section-heading">
          <div>
            <h2 id="account-overview-title">账号概览</h2>
            <p>以下信息来自当前登录账号。</p>
          </div>
          <span class="account-state" :class="{ disabled: profile.status !== 'ENABLED' }">
            <span class="state-dot" aria-hidden="true"></span>
            {{ profile.status === 'ENABLED' ? '账号启用' : '账号停用' }}
          </span>
        </div>
        <dl class="overview-grid">
          <div class="overview-item">
            <dt>角色数量</dt>
            <dd>{{ roleCount }}<small>个</small></dd>
            <p>{{ roleNames || '暂无角色' }}</p>
          </div>
          <div class="overview-item">
            <dt>权限数量</dt>
            <dd>{{ permissionCount }}<small>项</small></dd>
            <p>按角色并集生效</p>
          </div>
          <div class="overview-item">
            <dt>账号状态</dt>
            <dd class="state-value">{{ profile.status === 'ENABLED' ? '启用' : '停用' }}</dd>
            <p>{{ profile.mustChangePassword ? '需要修改初始密码' : '账号可正常使用' }}</p>
          </div>
          <div class="overview-item">
            <dt>创建时间</dt>
            <dd class="date-value">{{ formatDateTime(profile.createdAt) }}</dd>
            <p>北京时间（UTC+8）</p>
          </div>
        </dl>
      </section>

      <section id="profile-account" class="content-card surface-panel" aria-labelledby="profile-account-title">
        <div class="section-heading">
          <div>
            <h2 id="profile-account-title">账号资料</h2>
            <p>账号、角色和权限由服务端统一管理。</p>
          </div>
        </div>
        <dl class="account-facts">
          <div>
            <dt>账号</dt>
            <dd>{{ profile.username }}</dd>
          </div>
          <div>
            <dt>账号状态</dt>
            <dd>{{ profile.status === 'ENABLED' ? '启用' : '停用' }}</dd>
          </div>
          <div>
            <dt>角色</dt>
            <dd>{{ roleNames || '暂无角色' }}</dd>
          </div>
          <div>
            <dt>强制改密</dt>
            <dd>{{ profile.mustChangePassword ? '是' : '否' }}</dd>
          </div>
          <div class="fact-wide">
            <dt>权限</dt>
            <dd class="permission-text">{{ permissionText }}</dd>
          </div>
          <div>
            <dt>会话到期时间</dt>
            <dd>{{ formatDateTime(profile.sessionExpiresAt) }}</dd>
          </div>
          <div>
            <dt>创建时间</dt>
            <dd>{{ formatDateTime(profile.createdAt) }}</dd>
          </div>
        </dl>
      </section>

      <section id="profile-name" class="content-card surface-panel" aria-labelledby="profile-name-title">
        <div class="section-heading">
          <div>
            <h2 id="profile-name-title">显示名称</h2>
            <p>更新后展示在工作台、课程评论和个人中心。</p>
          </div>
        </div>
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
      </section>

      <section id="profile-password" class="content-card password-card surface-panel" aria-label="修改密码">
        <ChangePasswordForm
          :forced="profile.mustChangePassword"
          :can-submit="canSubmit"
          @success="handlePasswordSuccess"
          @session-invalid="goToLogin"
        />
      </section>
    </div>
  </main>
</template>

<style scoped>
.profile-page {
  color: var(--elp-text, #172033);
}

.profile-heading {
  align-items: center;
}

.profile-identity {
  display: flex;
  align-items: center;
  gap: 16px;
}

.avatar {
  display: grid;
  width: 58px;
  height: 58px;
  flex: 0 0 auto;
  place-items: center;
  border: 3px solid rgba(37, 99, 235, 0.12);
  border-radius: 50%;
  background: linear-gradient(135deg, var(--elp-primary, #2563eb), var(--elp-primary-dark, #1d4ed8));
  color: #fff;
  font-size: 23px;
  font-weight: 700;
  line-height: 1;
  box-shadow: 0 8px 20px rgba(37, 99, 235, 0.18);
}

.heading-description,
.section-heading p {
  margin: 7px 0 0;
  color: var(--elp-muted, #64748b);
  font-size: 13px;
  line-height: 1.65;
}

.page-status {
  min-height: 22px;
  margin: 0;
  color: var(--elp-muted, #64748b);
  font-size: 14px;
}

.spacer {
  margin-top: 0;
}

.profile-sections {
  display: grid;
  gap: 18px;
}

.overview-card {
  overflow: hidden;
  background:
    radial-gradient(circle at 92% 0%, rgba(37, 99, 235, 0.12), transparent 38%),
    var(--elp-surface, #fff);
}

.section-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

.section-heading h2,
.password-card :deep(.auth-form > h2) {
  margin: 0;
  color: var(--elp-navy, #101d3f);
  font-size: 19px;
  line-height: 1.4;
}

.overview-card > .section-heading,
.content-card > .section-heading {
  padding: 22px 24px 0;
}

.account-state {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  flex: 0 0 auto;
  padding: 6px 10px;
  border-radius: 999px;
  background: rgba(37, 99, 235, 0.09);
  color: var(--elp-primary-dark, #1d4ed8);
  font-size: 12px;
  font-weight: 600;
}

.account-state.disabled {
  background: #fef2f2;
  color: #b91c1c;
}

.state-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentColor;
}

.overview-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 1px;
  margin: 20px 0 0;
  padding: 1px;
  background: var(--elp-border, #e5eaf2);
}

.overview-item {
  min-width: 0;
  padding: 18px 20px;
  background: var(--elp-surface, #fff);
}

.overview-item dt {
  color: var(--elp-muted, #64748b);
  font-size: 13px;
}

.overview-item dd {
  margin: 8px 0 6px;
  color: var(--elp-navy, #101d3f);
  font-size: 26px;
  font-weight: 700;
  line-height: 1.2;
}

.overview-item dd small {
  margin-left: 4px;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
  font-weight: 400;
}

.overview-item dd.state-value {
  font-size: 22px;
}

.overview-item dd.date-value {
  font-size: 15px;
  line-height: 1.5;
}

.overview-item p {
  margin: 0;
  overflow: hidden;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
  line-height: 1.5;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.content-card {
  padding: 22px 24px 24px;
  scroll-margin-top: 84px;
}

.account-facts {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0;
  margin: 18px 0 0;
  border-top: 1px solid var(--elp-border, #e5eaf2);
  border-left: 1px solid var(--elp-border, #e5eaf2);
}

.account-facts > div {
  min-width: 0;
  padding: 14px 16px;
  border-right: 1px solid var(--elp-border, #e5eaf2);
  border-bottom: 1px solid var(--elp-border, #e5eaf2);
}

.account-facts dt {
  margin-bottom: 6px;
  color: var(--elp-muted, #64748b);
  font-size: 12px;
}

.account-facts dd {
  margin: 0;
  overflow-wrap: anywhere;
  color: var(--elp-text, #172033);
  font-size: 14px;
  line-height: 1.6;
}

.account-facts .fact-wide {
  grid-column: 1 / -1;
}

.permission-text {
  color: var(--elp-primary-dark, #1d4ed8);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
}

.conflict-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 16px;
  padding: 12px 14px;
  border-radius: 10px;
  background: rgba(37, 99, 235, 0.06);
  color: var(--elp-muted, #64748b);
  font-size: 13px;
}

.password-card {
  padding-top: 0;
}

.password-card :deep(.auth-form) {
  gap: 14px;
}

.password-card :deep(.form-hint),
.password-card :deep(.form-status) {
  color: var(--elp-muted, #64748b);
}

.password-card :deep(.password-fields .el-form-item) {
  margin-bottom: 18px;
}

@media (max-width: 1080px) {
  .overview-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .account-facts,
  .overview-grid {
    grid-template-columns: 1fr;
  }

  .profile-heading {
    align-items: stretch;
    flex-direction: column;
  }

  .profile-identity {
    align-items: flex-start;
  }

  .profile-heading .page-actions {
    width: 100%;
  }

  .profile-heading .page-actions :deep(.el-button) {
    flex: 1 1 auto;
  }

  .overview-card > .section-heading,
  .content-card > .section-heading {
    padding: 18px 18px 0;
  }

  .content-card {
    padding: 18px;
  }

  .password-card {
    padding-top: 0;
  }

  .account-facts .fact-wide {
    grid-column: auto;
  }

  .overview-item p {
    white-space: normal;
  }
}
</style>
