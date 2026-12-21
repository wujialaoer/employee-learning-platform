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
  <div class="login">
    <section class="login-brand" aria-hidden="true">
      <svg class="brand-star brand-star--one" viewBox="0 0 24 24" fill="none">
        <path d="m12 2 2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5L12 2Z" fill="currentColor" />
      </svg>
      <svg class="brand-star brand-star--two" viewBox="0 0 24 24" fill="none">
        <path d="m12 2 2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5L12 2Z" fill="currentColor" />
      </svg>

      <p class="brand-eyebrow">学习，让可能发生</p>
      <h1>每一次投入，<br />都是成长的开始。</h1>
      <p class="brand-lead">发现好课，跟随讲师，<br />用自己的节奏积累新的能力。</p>

      <div class="brand-art">
        <span class="brand-book">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
            <path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5z" />
            <path d="M4 20.5A2.5 2.5 0 0 1 6.5 18H20v3H6.5A2.5 2.5 0 0 1 4 18.5z" />
          </svg>
        </span>
        <span class="brand-vertical">保持好奇 · 持续成长</span>
        <span class="brand-ring">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">
            <path d="m12 2 2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5L12 2Z" />
          </svg>
        </span>
      </div>
    </section>

    <section class="login-panel" aria-labelledby="login-card-title">
      <div class="login-box">
        <h1 id="login-card-title">欢迎回来</h1>
        <p class="login-en">WELCOME BACK</p>
        <p class="login-sub">登录后，继续你的学习旅程</p>

        <LoginForm @success="handleSuccess" />

        <p v-if="hasRedirect" class="login-back" role="note">
          登录后将返回：<b>{{ redirectTarget }}</b>
        </p>

        <p class="login-sec">
          登录前已预取 CSRF 令牌，提交时校验 X-CSRF-Token；全程 HTTPS
          传输，密码由服务端 Argon2id 校验，前端不保存会话与令牌。
        </p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.login {
  display: grid;
  flex: 1;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  min-height: calc(100vh - 144px);
  background: #fff;
}

.login-brand {
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: center;
  overflow: hidden;
  padding: 0 clamp(36px, 6vw, 88px);
  background: linear-gradient(155deg, #0f766e 0%, #115e59 55%, #0f172a 100%);
  color: #fff;
}

.brand-star {
  position: absolute;
  color: #99f6e4;
  opacity: 0.55;
}

.brand-star--one {
  top: 14%;
  left: 12%;
  width: 26px;
  height: 26px;
}

.brand-star--two {
  top: 68%;
  left: 76%;
  width: 16px;
  height: 16px;
}

.brand-eyebrow {
  margin: 0;
  color: #99f6e4;
  font-size: 12px;
  letter-spacing: 3px;
}

.login-brand h1 {
  margin: 18px 0 20px;
  color: #fff;
  font-size: clamp(28px, 2.6vw, 34px);
  font-weight: 600;
  line-height: 1.45;
  letter-spacing: 0.01em;
}

.brand-lead {
  margin: 0;
  color: #ccfbf1;
  font-size: 13px;
  line-height: 1.9;
}

.brand-art {
  display: flex;
  align-items: center;
  gap: 28px;
  margin-top: 44px;
}

.brand-book {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 92px;
  height: 108px;
  border-radius: 12px;
  background: #14b8a6;
  box-shadow: 12px 12px 0 rgb(255 255 255 / 10%);
  color: #fff;
}

.brand-book svg {
  width: 42px;
  height: 42px;
}

.brand-vertical {
  color: #99f6e4;
  font-size: 12px;
  letter-spacing: 6px;
  writing-mode: vertical-rl;
}

.brand-ring {
  display: flex;
  flex: none;
  align-items: center;
  justify-content: center;
  width: 132px;
  height: 132px;
  border: 1px solid rgb(255 255 255 / 20%);
  border-radius: 50%;
  color: #99f6e4;
}

.brand-ring svg {
  width: 26px;
  height: 26px;
}

.login-panel {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 48px 32px;
  background: #fff;
}

.login-box {
  width: min(360px, 100%);
}

.login-box h1 {
  margin: 0;
  color: var(--elp-text);
  font-size: 24px;
  font-weight: 600;
  line-height: 1.4;
}

.login-en {
  margin: 6px 0 0;
  color: var(--elp-muted);
  font-size: 11px;
  letter-spacing: 3px;
}

.login-sub {
  margin: 14px 0 24px;
  color: var(--elp-muted);
  font-size: 13px;
}

.login-box :deep(.login-fields .el-form-item) {
  margin-bottom: 18px;
}

.login-box :deep(.login-fields .el-input__wrapper) {
  min-height: 40px;
  border-radius: var(--elp-radius-sm);
}

.login-box :deep(.login-fields .el-button--primary) {
  width: 100%;
  height: 40px;
  border-radius: var(--elp-radius-sm);
  font-size: 14px;
  letter-spacing: 0;
}

.login-back {
  margin: 12px 0 0;
  color: var(--elp-muted);
  font-size: 12px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.login-back b {
  color: var(--elp-text);
  font-weight: 500;
}

.login-sec {
  margin: 18px 0 0;
  padding-top: 14px;
  border-top: 1px solid var(--elp-hairline);
  color: var(--elp-muted);
  font-size: 12px;
  line-height: 1.8;
}

@media (max-width: 880px) {
  .login {
    grid-template-columns: minmax(0, 1fr);
    min-height: auto;
  }

  .login-brand {
    display: none;
  }

  .login-panel {
    padding: 40px 20px;
  }
}
</style>
