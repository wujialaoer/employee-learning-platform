<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { loginLocation, resolveRedirectTarget } from '@/api/auth/redirect'
import ChangePasswordForm from '@/components/auth/ChangePasswordForm.vue'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

/** 强制改密还是主动改密：只读消费 Store 已有状态，不新增共享动作。 */
const forced = computed(() => userStore.mustChangePassword)
const canSubmit = computed(() => userStore.isAuthenticated)
const accountName = computed(() => userStore.user?.displayName ?? '')

/** 改密成功后的回跳目标：优先原始站内地址，否则服务端 homePath。 */
const redirectTarget = computed(() => resolveRedirectTarget(route.query.redirect, userStore.homePath))

async function handleSuccess(): Promise<void> {
  await router.replace(redirectTarget.value)
}

async function handleSessionInvalid(): Promise<void> {
  await router.replace(loginLocation(redirectTarget.value))
}

async function backHome(): Promise<void> {
  await router.replace(resolveRedirectTarget('', userStore.homePath))
}
</script>

<template>
  <el-card class="narrow-card auth-card">
    <template #header>
      <div class="brand">
        <strong class="brand-title">修改密码</strong>
        <span class="muted brand-subtitle">
          {{ forced ? '首次登录或密码被重置后必须先修改密码' : '账号安全设置' }}
        </span>
      </div>
    </template>

    <p class="muted account" role="note">
      当前账号：<span class="account-name">{{ accountName }}</span>
    </p>

    <el-alert
      v-if="!canSubmit"
      class="spacer"
      type="warning"
      :closable="false"
      show-icon
      title="会话状态尚未恢复"
      description="页面刷新后需要先恢复服务端会话才能修改密码。请返回登录页重新登录，再回到本页完成改密。"
    >
      <el-button type="primary" plain @click="handleSessionInvalid">返回登录</el-button>
    </el-alert>

    <ChangePasswordForm
      v-if="canSubmit"
      class="spacer"
      :forced="forced"
      :can-submit="canSubmit"
      @success="handleSuccess"
      @session-invalid="handleSessionInvalid"
    />

    <div v-if="canSubmit && !forced" class="spacer back-home">
      <el-button type="info" plain @click="backHome">暂不修改，返回工作台</el-button>
    </div>
  </el-card>
</template>

<style scoped>
.auth-card {
  width: min(560px, 100%);
}

.brand {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.brand-title {
  font-size: 18px;
}

.brand-subtitle {
  font-size: 13px;
}

.account {
  margin: 0;
  font-size: 13px;
}

.account-name {
  color: #1f2937;
  font-weight: 600;
}
</style>
