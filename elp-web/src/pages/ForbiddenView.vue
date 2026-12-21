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
  <main class="state-page" aria-labelledby="forbidden-title">
    <section class="state-card ui-card">
      <span class="state-icon" aria-hidden="true">403</span>
      <span class="state-code">403</span>
      <h1 id="forbidden-title">无权访问</h1>
      <p class="state-description">当前账号无权访问该页面。</p>
      <p class="state-hint">如需访问，请联系管理员确认账号权限。你可以先返回工作台，再选择有权限的页面。</p>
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
  background: var(--elp-primary-soft);
  color: var(--elp-primary);
  font-size: 16px;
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

@media (max-width: 520px) {
  .state-card {
    padding: 28px 20px;
  }
}
</style>
