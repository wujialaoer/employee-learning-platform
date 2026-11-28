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
  <el-card class="narrow-card auth-card">
    <template #header>
      <div class="brand">
        <strong class="brand-title">企业员工学习平台</strong>
        <span class="muted brand-subtitle">内部学习与课程管理平台</span>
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
</style>
