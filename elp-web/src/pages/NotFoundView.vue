<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { loginLocation, resolveRedirectTarget } from '@/api/auth/redirect'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const homeTarget = computed(() => resolveRedirectTarget('', userStore.homePath))
const loginTarget = computed(() => resolveRedirectTarget(route.query.from, userStore.homePath))

async function goHome(): Promise<void> {
  await router.replace(
    userStore.isAuthenticated ? homeTarget.value : loginLocation(loginTarget.value),
  )
}
</script>

<template>
  <main class="state-page" aria-labelledby="not-found-title">
    <section class="state-card surface-panel">
      <span class="state-icon" aria-hidden="true">
        <svg viewBox="0 0 24 24">
          <path d="M14 3H6.5A1.5 1.5 0 0 0 5 4.5v15A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5V8l-5-5Z" />
          <path d="M14 3v5h5M9 13h6M9 17h4" />
        </svg>
      </span>
      <span class="state-code">404</span>
      <h1 id="not-found-title">页面不存在</h1>
      <p class="state-description">资源不存在或不可见。</p>
      <p class="state-hint">链接可能已失效，或当前账号无法查看该资源。你可以返回工作台后重新查找。</p>
      <div class="state-actions">
        <el-button type="primary" @click="goHome">
          {{ userStore.isAuthenticated ? '返回工作台' : '返回登录' }}
        </el-button>
      </div>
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
    radial-gradient(circle at 50% 0%, rgb(37 99 235 / 10%), transparent 42%),
    var(--elp-surface);
  text-align: center;
}

.state-icon {
  display: grid;
  width: 72px;
  height: 72px;
  margin: 0 auto;
  place-items: center;
  border: 1px solid #dbeafe;
  border-radius: 22px;
  background: var(--elp-primary-soft);
  color: var(--elp-primary-dark);
  box-shadow: 0 10px 24px rgb(37 99 235 / 10%);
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
  color: var(--elp-primary);
  font-size: 13px;
  font-weight: 750;
  letter-spacing: 0.2em;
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
