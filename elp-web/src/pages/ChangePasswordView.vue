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
const accountName = computed(
  () => userStore.user?.displayName || userStore.user?.username || '当前账号',
)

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
  <main class="page-stack password-page">
    <header class="page-heading password-heading">
      <div class="page-heading-copy">
        <h1 id="password-page-title">修改密码</h1>
        <p class="muted">
          {{ forced ? '首次登录或密码被重置后必须先修改密码' : '更新当前账号的登录密码，其他设备需要重新登录' }}
        </p>
      </div>
      <div v-if="canSubmit && !forced" class="page-actions">
        <el-button @click="backHome">暂不修改，返回工作台</el-button>
      </div>
    </header>

    <section class="password-panel ui-card" aria-labelledby="password-page-title">
      <div class="ui-card-h password-card-head">
        <div class="password-title">
          <h2>修改密码</h2>
          <span class="ui-pill" :class="forced ? 'run' : 'ok'">
            {{ forced ? '强制改密' : '主动修改' }}
          </span>
        </div>
        <span class="ui-meta">当前账号：{{ accountName }}</span>
      </div>

      <div class="ui-card-b">
        <p class="ui-hint card-hint">
          初始密码仅用于首次登录；修改成功后其他会话立即失效。
        </p>

        <el-alert
          v-if="!canSubmit"
          class="session-alert"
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
          class="password-form"
          :forced="forced"
          :can-submit="canSubmit"
          @success="handleSuccess"
          @session-invalid="handleSessionInvalid"
        />

        <p class="security-footnote">
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M12 3 4.5 6v5.5c0 4.4 3.2 7.7 7.5 9.5 4.3-1.8 7.5-5.1 7.5-9.5V6L12 3Z" />
            <path d="m8.8 12 2.1 2.1 4.3-4.3" />
          </svg>
          请使用未在其他平台使用过的密码，并妥善保管。
        </p>
      </div>
    </section>
  </main>
</template>

<style scoped>
.password-page {
  min-width: 0;
}

.password-heading {
  align-items: flex-end;
}

.password-panel {
  width: min(560px, 100%);
  justify-self: center;
}

.password-card-head {
  gap: 12px;
}

.password-title {
  display: flex;
  align-items: center;
  gap: 10px;
}

.password-panel :deep(.auth-form > h2) {
  display: none;
}

.card-hint {
  margin: 0 0 16px;
}

.session-alert {
  margin-bottom: 18px;
}

.password-form {
  margin-top: 4px;
}

.security-footnote {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 22px 0 0;
  padding-top: 18px;
  border-top: 1px solid var(--elp-hairline);
  color: var(--elp-muted);
  font-size: 12px;
  line-height: 1.65;
}

.security-footnote svg {
  flex: 0 0 auto;
  width: 16px;
  height: 16px;
  margin-top: 1px;
  fill: none;
  stroke: var(--elp-primary);
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.7;
}

@media (max-width: 640px) {
  .password-heading {
    align-items: stretch;
    flex-direction: column;
  }
}
</style>
