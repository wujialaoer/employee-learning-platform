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
  <div class="login-page">
    <div class="login-layout">
      <section class="brand-panel" aria-hidden="true">
        <div class="brand-panel-glow"></div>
        <div class="brand-panel-top">
          <span class="panel-logo">学</span>
          <span>企业员工学习平台</span>
        </div>

        <div class="brand-copy">
          <p class="brand-tag">学习，让可能发生</p>
          <h1>每一次投入，<br />都是成长的开始。</h1>
          <p class="brand-desc">发现好课，跟随讲师，<br />用自己的节奏积累新的能力。</p>
        </div>

        <div class="brand-art">
          <span class="art-orbit art-orbit--outer"></span>
          <span class="art-orbit art-orbit--inner"></span>
          <span class="art-axis art-axis--horizontal"></span>
          <span class="art-axis art-axis--vertical"></span>
          <svg class="art-star art-star--large" viewBox="0 0 24 24" fill="none">
            <path d="m12 2 2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5L12 2Z" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
          <svg class="art-star art-star--small" viewBox="0 0 24 24" fill="none">
            <path d="m12 2 2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5L12 2Z" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
          <svg class="art-book" viewBox="0 0 150 132" fill="none">
            <path d="M22 27.5 72 18l55 13v85l-55-11-50 9v-86.5Z" fill="#1d4ed8" opacity=".55" />
            <path d="M35 17 87 10l51 12v84l-51-10-52 10V17Z" fill="#3b82f6" />
            <path d="m87 10 2 86" stroke="#93c5fd" stroke-width="2" opacity=".65" />
            <path d="M51 42h22M51 53h22M101 40h21M101 51h21M101 62h14" stroke="#eff6ff" stroke-width="4" stroke-linecap="round" />
            <path d="M58 79c8-6 16-7 24-3v23c-8-4-16-3-24 3V79Z" fill="#bfdbfe" opacity=".85" />
            <path d="M101 75c8-5 16-5 23-1v20c-7-4-15-4-23 1V75Z" fill="#bfdbfe" opacity=".85" />
          </svg>
          <span class="art-caption art-caption--top">保持好奇</span>
          <span class="art-caption art-caption--bottom">持续成长</span>
        </div>
      </section>

      <section class="login-card" aria-labelledby="login-card-title">
        <div class="login-card-heading">
          <span class="login-kicker">WELCOME BACK</span>
          <h2 id="login-card-title">欢迎回来</h2>
          <p>登录后，继续你的学习旅程</p>
        </div>

        <LoginForm @success="handleSuccess" />

        <p v-if="hasRedirect" class="redirect-note" role="note">
          登录后将返回：{{ redirectTarget }}
        </p>

        <div class="login-security">
          <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path d="M12 3 5 6v5c0 4.5 2.8 8.1 7 10 4.2-1.9 7-5.5 7-10V6l-7-3Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" />
            <path d="m9 12 2 2 4-4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
          <p>账号由企业统一分配，不提供公开注册、自助找回或第三方登录。安全令牌仅保存在浏览器内存中。</p>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  position: relative;
  display: grid;
  min-height: calc(100vh - 144px);
  place-items: center;
  overflow: hidden;
  padding: 52px 32px;
  background:
    radial-gradient(circle at 88% 8%, rgb(219 234 254 / 70%), transparent 28%),
    radial-gradient(circle at 6% 92%, rgb(191 219 254 / 38%), transparent 25%),
    #f5f7fb;
}

.login-page::before {
  position: absolute;
  inset: 0;
  background-image: radial-gradient(rgb(148 163 184 / 20%) 0.7px, transparent 0.7px);
  background-size: 18px 18px;
  content: '';
  mask-image: linear-gradient(120deg, transparent 20%, #000 75%, transparent);
  pointer-events: none;
}

.login-layout {
  position: relative;
  z-index: 1;
  display: grid;
  grid-template-columns: minmax(0, 1.06fr) minmax(390px, 0.94fr);
  gap: 54px;
  align-items: stretch;
  width: min(1160px, 100%);
}

.brand-panel {
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  min-height: 592px;
  overflow: hidden;
  padding: 42px 48px 38px;
  border: 1px solid rgb(147 197 253 / 16%);
  border-radius: 28px;
  background:
    radial-gradient(circle at 80% 74%, rgb(59 130 246 / 24%), transparent 34%),
    linear-gradient(150deg, #1e3a8a 0%, #172554 54%, #101d3f 100%);
  color: #dbeafe;
  box-shadow: 0 26px 60px rgb(15 23 42 / 18%);
}

.brand-panel::after {
  position: absolute;
  top: -180px;
  right: -160px;
  width: 420px;
  height: 420px;
  border: 1px solid rgb(147 197 253 / 10%);
  border-radius: 50%;
  box-shadow: 0 0 0 64px rgb(147 197 253 / 3%), 0 0 0 128px rgb(147 197 253 / 2%);
  content: '';
}

.brand-panel-glow {
  position: absolute;
  bottom: -90px;
  left: -70px;
  width: 300px;
  height: 300px;
  border-radius: 50%;
  background: rgb(37 99 235 / 20%);
  filter: blur(60px);
}

.brand-panel-top {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: center;
  gap: 10px;
  color: #eff6ff;
  font-size: 14px;
  font-weight: 650;
  letter-spacing: 0.04em;
}

.panel-logo {
  display: grid;
  width: 32px;
  height: 32px;
  place-items: center;
  border: 1px solid rgb(191 219 254 / 38%);
  border-radius: 9px;
  background: rgb(255 255 255 / 10%);
  font-size: 14px;
}

.brand-copy {
  position: relative;
  z-index: 2;
  margin-top: 44px;
}

.brand-tag {
  margin: 0 0 20px;
  color: #93c5fd;
  font-size: 13px;
  letter-spacing: 0.28em;
}

.brand-copy h1 {
  margin: 0;
  color: #fff;
  font-size: clamp(34px, 3.3vw, 44px);
  font-weight: 750;
  line-height: 1.45;
  letter-spacing: 0.01em;
}

.brand-desc {
  margin: 22px 0 0;
  color: #bfdbfe;
  font-size: 15px;
  line-height: 1.9;
}

.brand-art {
  position: relative;
  z-index: 2;
  width: 280px;
  height: 176px;
  margin: 28px 0 0 auto;
}

.art-orbit {
  position: absolute;
  top: 50%;
  left: 56%;
  border: 1px solid rgb(147 197 253 / 28%);
  border-radius: 50%;
  transform: translate(-50%, -50%);
}

.art-orbit--outer {
  width: 176px;
  height: 176px;
}

.art-orbit--inner {
  width: 116px;
  height: 116px;
  border-color: rgb(147 197 253 / 16%);
}

.art-axis {
  position: absolute;
  top: 50%;
  left: 56%;
  background: rgb(147 197 253 / 16%);
  transform: translate(-50%, -50%);
}

.art-axis--horizontal {
  width: 228px;
  height: 1px;
}

.art-axis--vertical {
  width: 1px;
  height: 190px;
}

.art-book {
  position: absolute;
  bottom: 4px;
  left: 68px;
  width: 126px;
  filter: drop-shadow(0 18px 20px rgb(2 6 23 / 32%));
  transform: rotate(-7deg);
}

.art-star {
  position: absolute;
  color: #bfdbfe;
}

.art-star--large {
  top: 16px;
  right: 14px;
  width: 46px;
  height: 46px;
  filter: drop-shadow(0 0 16px rgb(147 197 253 / 34%));
}

.art-star--small {
  top: 54px;
  left: 24px;
  width: 19px;
  height: 19px;
  color: #60a5fa;
}

.art-caption {
  position: absolute;
  color: #93c5fd;
  font-size: 11px;
  letter-spacing: 0.32em;
  writing-mode: vertical-rl;
}

.art-caption--top {
  top: 20px;
  left: 88px;
}

.art-caption--bottom {
  right: 62px;
  bottom: 22px;
}

.login-card {
  display: flex;
  flex-direction: column;
  justify-content: center;
  min-height: 592px;
  padding: 46px 48px 38px;
  border: 1px solid rgb(226 232 240 / 86%);
  border-radius: 28px;
  background: rgb(255 255 255 / 96%);
  box-shadow: 0 26px 60px rgb(15 23 42 / 10%);
}

.login-card-heading {
  margin-bottom: 30px;
}

.login-kicker {
  color: var(--elp-primary);
  font-size: 10px;
  font-weight: 750;
  letter-spacing: 0.24em;
}

.login-card-heading h2 {
  margin: 10px 0 8px;
  color: #0f172a;
  font-size: 30px;
  font-weight: 750;
  letter-spacing: 0.01em;
}

.login-card-heading p {
  margin: 0;
  color: var(--elp-muted);
  font-size: 14px;
}

.redirect-note {
  margin: 18px 0 0;
  padding: 10px 12px;
  border-radius: 10px;
  background: #f8fafc;
  color: var(--elp-muted);
  font-size: 12px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.login-security {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  margin-top: 28px;
  padding-top: 20px;
  border-top: 1px solid #edf1f6;
  color: #94a3b8;
}

.login-security svg {
  flex: 0 0 auto;
  width: 18px;
  height: 18px;
  margin-top: 2px;
  color: #60a5fa;
}

.login-security p {
  margin: 0;
  font-size: 11px;
  line-height: 1.75;
}

@media (max-width: 1040px) {
  .login-layout {
    grid-template-columns: minmax(0, 1fr) minmax(360px, 0.9fr);
    gap: 30px;
  }

  .brand-panel,
  .login-card {
    padding-right: 34px;
    padding-left: 34px;
  }
}

@media (max-width: 880px) {
  .login-page {
    min-height: calc(100vh - 164px);
    padding: 34px 20px;
  }

  .login-layout {
    grid-template-columns: minmax(0, 520px);
  }

  .brand-panel {
    display: none;
  }

  .login-card {
    min-height: auto;
    padding: 38px;
  }
}

@media (max-width: 520px) {
  .login-page {
    padding: 20px 12px;
  }

  .login-card {
    padding: 30px 22px;
    border-radius: 20px;
  }

  .login-card-heading h2 {
    font-size: 26px;
  }
}
</style>
