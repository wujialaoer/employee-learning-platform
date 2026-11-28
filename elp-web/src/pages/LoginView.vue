<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { changePasswordLocation, resolveRedirectTarget } from '@/api/auth/redirect'
import type { LoginResult } from '@/api/auth/types'
import LoginForm from '@/components/auth/LoginForm.vue'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const hasRedirect = computed(
  () => typeof route.query.redirect === 'string' && route.query.redirect.length > 0,
)
const redirectTarget = computed(() => resolveRedirectTarget(route.query.redirect, userStore.homePath))

async function handleSuccess(result: LoginResult): Promise<void> {
  const target = resolveRedirectTarget(route.query.redirect, result.homePath)
  if (result.mustChangePassword) {
    await router.replace(changePasswordLocation(target))
    return
  }
  await router.replace(target)
}
</script>

<template>
  <div class="login-split">
    <!-- 左侧品牌面板：纯装饰视觉，读屏用户直接进入右侧表单。 -->
    <section class="brand-panel" aria-hidden="true">
      <div class="brand-copy">
        <p class="brand-tag">企业内部学习平台</p>
        <h2 class="brand-slogan">每一次学习，<br />都是能力的累积。</h2>
        <p class="brand-desc">
          课程由企业统一管理与分配，<br />用企业的节奏，让团队持续成长。
        </p>
      </div>
      <div class="brand-deco" aria-hidden="true">
        <span class="deco-ring" aria-hidden="true"></span>
        <svg class="deco-book" viewBox="0 0 64 56" fill="none" xmlns="http://www.w3.org/2000/svg">
          <rect x="6" y="6" width="40" height="44" rx="4" fill="#3b82f6" />
          <rect x="14" y="12" width="40" height="44" rx="4" fill="#60a5fa" />
          <path d="M24 24h20M24 30h20M24 36h12" stroke="#eff6ff" stroke-width="3" stroke-linecap="round" />
        </svg>
        <span class="deco-vertical" aria-hidden="true">保持好奇 · 持续成长</span>
      </div>
    </section>

    <el-card class="login-card">
      <template #header>
        <div class="welcome">
          <strong class="welcome-title">欢迎回来</strong>
          <span class="muted welcome-subtitle">登录后，继续你的学习旅程</span>
        </div>
      </template>

      <LoginForm @success="handleSuccess" />

      <p v-if="hasRedirect" class="muted spacer" role="note">
        登录后将返回站内目标页面：{{ redirectTarget }}。安全令牌只保存在浏览器内存中，不会写入本地存储或页面地址。
      </p>

      <div class="notes spacer">
        <p class="muted">
          演示环境说明：账号由企业统一分配，平台不提供公开注册、自助找回密码或第三方登录；初始密码由管理员在部署时提供，首次登录必须先修改初始密码。
        </p>
        <p class="muted">
          账号停用提示：收到“该账号已停用”提示时，请联系系统管理员恢复账号后再登录。
        </p>
      </div>
    </el-card>
  </div>
</template>

<style scoped>
.login-split {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  align-items: stretch;
  gap: 32px;
  width: min(1200px, 100%);
  margin: 32px auto;
  padding: 0 12px;
}

/* 左侧品牌面板：深蓝渐变 + 装饰图形，纯视觉。 */
.brand-panel {
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  overflow: hidden;
  min-height: 560px;
  padding: 48px 44px;
  border-radius: 16px;
  background: linear-gradient(160deg, #1e3a8a 0%, #1e2f5e 55%, #172554 100%);
  color: #e2e8f0;
}

.brand-copy {
  display: grid;
  gap: 18px;
}

.brand-tag {
  margin: 0;
  color: #93c5fd;
  font-size: 13px;
  letter-spacing: 4px;
}

.brand-slogan {
  margin: 0;
  color: #fff;
  font-size: 34px;
  line-height: 1.5;
  font-weight: 700;
}

.brand-desc {
  margin: 0;
  color: #cbd5e1;
  font-size: 15px;
  line-height: 1.9;
}

.brand-deco {
  position: relative;
  display: flex;
  align-items: flex-end;
  gap: 16px;
  min-height: 160px;
}

.deco-ring {
  position: absolute;
  right: 12%;
  top: -40px;
  width: 180px;
  height: 180px;
  border: 1px solid rgb(147 197 253 / 35%);
  border-radius: 50%;
}

.deco-book {
  width: 96px;
  height: 84px;
  filter: drop-shadow(0 12px 24px rgb(0 0 0 / 25%));
}

.deco-vertical {
  align-self: flex-end;
  padding-bottom: 8px;
  color: #93c5fd;
  font-size: 13px;
  letter-spacing: 6px;
  writing-mode: vertical-rl;
}

/* 右侧登录卡。 */
.login-card {
  display: flex;
  flex-direction: column;
  justify-content: center;
}

/* 参考布局：登录主按钮占满整行。 */
.login-card :deep(.login-fields .el-button--primary:not(.is-link)) {
  width: 100%;
}

.welcome {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.welcome-title {
  font-size: 24px;
}

.welcome-subtitle {
  font-size: 14px;
}

.notes {
  display: grid;
  gap: 6px;
  padding-top: 12px;
  border-top: 1px solid #e5e7eb;
}

.notes p {
  margin: 0;
  font-size: 13px;
  line-height: 1.6;
}

@media (max-width: 960px) {
  .login-split {
    grid-template-columns: 1fr;
  }

  .brand-panel {
    display: none;
  }
}
</style>
