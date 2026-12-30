import { useRouter } from 'vue-router'

import { isSessionLost } from '@/api/auth/auth'
import { loginLocation } from '@/api/auth/redirect'
import { useUserStore } from '@/stores/user'

/**
 * 统一处理接口调用返回的会话失效（401）：清理本地用户会话并安全回跳登录页。
 * 返回 `true` 表示已接管处理，调用方应直接 return，避免继续渲染错误提示。
 */
export function useSessionGuard() {
  const router = useRouter()
  const userStore = useUserStore()

  async function handleSessionLost(error: unknown, redirectPath: string): Promise<boolean> {
    if (!isSessionLost(error)) return false
    userStore.clearSession()
    await router.replace(loginLocation(redirectPath))
    return true
  }

  return { userStore, handleSessionLost }
}
