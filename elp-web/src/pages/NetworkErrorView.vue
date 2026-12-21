<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { loginLocation, resolveRedirectTarget } from '@/api/auth/redirect'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const retrying = ref(false)
const retryFailed = ref(false)

const fromPath = computed(() => resolveRedirectTarget(route.query.redirect, userStore.homePath))
const homeTarget = computed(() => resolveRedirectTarget('', userStore.homePath))

async function retry(): Promise<void> {
  if (retrying.value) return
  retrying.value = true
  retryFailed.value = false
  try {
    const restored = await userStore.restoreSession(true)
    if (restored.status === 'authenticated') {
      const target = fromPath.value
      await router.replace(target)
      return
    }
    retryFailed.value = true
  } catch {
    retryFailed.value = true
  } finally {
    retrying.value = false
  }
}

async function goHome(): Promise<void> {
  await router.replace(
    userStore.isAuthenticated ? homeTarget.value : loginLocation(fromPath.value),
  )
}
</script>

<template>
  <main class="state-page" aria-labelledby="network-error-title">
    <section class="state-card ui-card">
      <span class="state-icon" aria-hidden="true">!</span>
      <span class="state-code">网络异常</span>
      <h1 id="network-error-title">暂时无法连接服务</h1>
      <p class="state-description">暂时无法连接服务，会话未失效；可稍后重试。</p>
      <p class="state-hint">重试会重新检查网络与会话状态，不会显示服务器内部错误信息。</p>
      <div class="state-actions">
        <el-button type="primary" :loading="retrying" @click="retry">重试</el-button>
        <el-button @click="goHome">
          {{ userStore.isAuthenticated ? '返回工作台' : '返回登录' }}
        </el-button>
      </div>
      <p role="alert" class="retry-hint">
        <span v-if="retryFailed" aria-live="polite">重试仍失败，请检查网络后再次尝试。</span>
      </p>
    </section>
  </main>
</template>

<style scoped>
.state-page {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: calc(100vh - 280px);
  padding: 32px 16px;
}

.state-card {
  width: min(620px, 100%);
  padding: 40px 48px;
  text-align: center;
}

.state-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 56px;
  height: 56px;
  border-radius: 50%;
  background: var(--elp-warning-soft);
  color: var(--elp-warning);
  font-size: 20px;
  font-weight: 600;
}

.state-code {
  display: block;
  margin-top: 14px;
  color: var(--elp-muted);
  font-size: 12px;
  letter-spacing: 2px;
}

.state-card h1 {
  margin: 8px 0 0;
  color: var(--elp-text);
  font-size: 20px;
  font-weight: 600;
}

.state-description {
  margin: 10px 0 0;
  color: var(--elp-muted);
  font-size: 13px;
  line-height: 1.8;
}

.state-hint {
  margin: 8px auto 0;
  max-width: 440px;
  color: var(--elp-muted);
  font-size: 12px;
  line-height: 1.8;
}

.state-actions {
  display: flex;
  justify-content: center;
  gap: 10px;
  margin-top: 22px;
}

.retry-hint {
  min-height: 1.5em;
  margin: 14px 0 0;
  color: var(--elp-danger);
  font-size: 12px;
  line-height: 1.6;
}

@media (max-width: 520px) {
  .state-card {
    padding: 28px 20px;
  }
}
</style>
