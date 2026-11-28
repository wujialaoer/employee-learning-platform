<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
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
  clearAuthMemory()
  userStore.clearSession()
  clearUserScopedBrowserState()
  profile.value = null
  draftDisplayName.value = ''
}

async function goToLogin(): Promise<void> {
  await router.replace(loginLocation('/profile'))
}

async function loadProfile(preserveDraft = false): Promise<void> {
  if (loading.value) return
  loading.value = true
  loadError.value = ''
  saveError.value = ''
  versionConflict.value = false
  statusText.value = '正在加载个人资料……'

  try {
    const data = await fetchCurrentProfile()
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
    loadError.value = describeAuthError(error).message
    statusText.value = '个人资料加载失败，请重试。'
  } finally {
    loading.value = false
  }
}

async function handleSave(payload: UpdateDisplayNamePayload): Promise<void> {
  if (!profile.value || submitting.value) return
  submitting.value = true
  saveError.value = ''
  versionConflict.value = false
  statusText.value = '正在保存显示名称，请稍候……'

  try {
    const updated = await updateDisplayName(payload)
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
    const display = describeAuthError(error)
    saveError.value = display.message
    if (display.code === 'VERSION_CONFLICT') {
      versionConflict.value = true
      statusText.value = '数据已被他人修改，请重新加载最新资料后再提交。'
    } else if (isSessionLost(error)) {
      clearLocalSession()
      statusText.value = '登录状态已失效，请重新登录。'
      await goToLogin()
      return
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
  await router.replace(loginLocation(''))
}

onMounted(() => {
  void loadProfile()
})
</script>

<template>
  <main class="profile-page">
    <el-card class="profile-card">
      <template #header>
        <div class="profile-heading">
          <div>
            <h1>个人中心</h1>
            <p class="muted">查看账号资料、修改显示名称、主动修改密码或退出登录。</p>
          </div>
          <el-button
            type="info"
            plain
            :loading="loggingOut"
            :disabled="loading || submitting"
            @click="handleLogout"
          >
            退出登录
          </el-button>
        </div>
      </template>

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

      <section v-else-if="profile" class="profile-content" aria-labelledby="profile-details-title">
        <h2 id="profile-details-title">账号资料</h2>
        <el-descriptions :column="2" border>
          <el-descriptions-item label="账号">{{ profile.username }}</el-descriptions-item>
          <el-descriptions-item label="账号状态">{{ profile.status === 'ENABLED' ? '启用' : '停用' }}</el-descriptions-item>
          <el-descriptions-item label="角色">{{ profile.roles.map((role) => role.name).join('、') }}</el-descriptions-item>
          <el-descriptions-item label="强制改密">{{ profile.mustChangePassword ? '是' : '否' }}</el-descriptions-item>
          <el-descriptions-item label="权限" :span="2">{{ profile.permissions.join('、') }}</el-descriptions-item>
          <el-descriptions-item label="会话到期时间">{{ formatDateTime(profile.sessionExpiresAt) }}</el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ formatDateTime(profile.createdAt) }}</el-descriptions-item>
        </el-descriptions>

        <section class="section-block" aria-labelledby="profile-name-title">
          <h2 id="profile-name-title">显示名称</h2>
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

        <section class="section-block" aria-labelledby="profile-password-title">
          <h2 id="profile-password-title">修改密码</h2>
          <ChangePasswordForm
            :forced="profile.mustChangePassword"
            :can-submit="canSubmit"
            @success="handlePasswordSuccess"
            @session-invalid="goToLogin"
          />
        </section>
      </section>
    </el-card>
  </main>
</template>

<style scoped>
.profile-page {
  min-height: 100vh;
  padding: 32px 20px;
  background: #f5f7fa;
}

.profile-card {
  width: min(920px, 100%);
  margin: 0 auto;
}

.profile-heading,
.profile-heading > div {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.profile-heading {
  flex-direction: row;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
}

.profile-heading h1,
.profile-content h2 {
  margin: 0;
}

.profile-heading h1 {
  font-size: 22px;
}

.profile-content h2 {
  margin-bottom: 16px;
  font-size: 18px;
}

.muted,
.page-status {
  margin: 0;
  color: #6b7280;
  font-size: 14px;
}

.page-status {
  margin-bottom: 16px;
  min-height: 22px;
  color: #374151;
}

.spacer,
.section-block {
  margin-top: 20px;
}

.section-block {
  padding-top: 20px;
  border-top: 1px solid #e5e7eb;
}

.conflict-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 16px;
  color: #6b7280;
  font-size: 13px;
}
</style>
