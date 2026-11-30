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
    <section class="state-card surface-panel">
      <span class="state-icon" aria-hidden="true">
        <svg viewBox="0 0 24 24">
          <path d="M8.5 16.5a5 5 0 0 1 7 0M5 13a10 10 0 0 1 14 0M2 9.5a14.5 14.5 0 0 1 20 0" />
          <path d="M12 20h.01M3 3l18 18" />
        </svg>
      </span>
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
  display: grid;
  min-width: 0;
  justify-items: center;
}

.state-card {
  position: relative;
  width: min(620px, 100%);
  overflow: hidden;
  padding: 42px 36px;
  background:
    radial-gradient(circle at 50% 0%, rgb(217 119 6 / 9%), transparent 42%),
    var(--elp-surface);
  text-align: center;
}

.state-icon {
  display: grid;
  width: 72px;
  height: 72px;
  margin: 0 auto;
  place-items: center;
  border: 1px solid #fed7aa;
  border-radius: 22px;
  background: #fff7ed;
  color: var(--elp-warning);
  box-shadow: 0 10px 24px rgb(217 119 6 / 10%);
}

.state-icon svg {
  width: 36px;
  height: 36px;
  fill: none;
  stroke: currentColor;
  stroke-linecap: round;
  stroke-linejoin: round;
  stroke-width: 1.6;
}

.state-code {
  display: block;
  margin-top: 22px;
  color: var(--elp-warning);
  font-size: 13px;
  font-weight: 750;
  letter-spacing: 0.12em;
}

.state-card h1 {
  margin: 8px 0 0;
  color: var(--elp-navy);
  font-size: 28px;
  line-height: 1.35;
}

.state-description {
  margin: 12px 0 0;
  color: var(--elp-text);
  font-size: 15px;
  line-height: 1.7;
}

.state-hint {
  max-width: 440px;
  margin: 8px auto 0;
  color: var(--elp-muted);
  font-size: 13px;
  line-height: 1.75;
}

.state-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
  margin-top: 26px;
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
    padding: 30px 20px;
  }

  .state-card h1 {
    font-size: 24px;
  }

  .state-actions .el-button {
    width: 100%;
  }
}
</style>
