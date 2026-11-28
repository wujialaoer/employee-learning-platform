<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { useUserStore } from '@/stores/user'
import { resolveRedirectTarget } from '@/api/auth/redirect'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

const retrying = ref(false)
const retryFailed = ref(false)

const fromPath = computed(() => resolveRedirectTarget(route.query.redirect, userStore.homePath))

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
</script>

<template>
  <el-result
    icon="warning"
    title="网络异常"
    sub-title="暂时无法连接服务，会话未失效；可稍后重试。"
  >
    <template #extra>
      <el-button type="primary" :loading="retrying" @click="retry">重试</el-button>
      <el-button @click="$router.push('/')">返回首页</el-button>
    </template>
  </el-result>
  <p role="alert" class="retry-hint">
    <span v-if="retryFailed" aria-live="polite">重试仍失败，请检查网络后再次尝试。</span>
  </p>
</template>

<style scoped>
.retry-hint {
  min-height: 1.5em;
  text-align: center;
  color: var(--el-color-danger);
}
</style>
