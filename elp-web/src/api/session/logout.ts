import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

export { clearUserScopedBrowserState } from '@/api/client'

const LOGOUT_PATH = '/auth/logout'

/** 注销当前服务端会话；成功后由页面统一清理内存和用户域浏览器状态。 */
export async function logout(): Promise<void> {
  const response = await apiClient.post<ApiEnvelope<unknown>>(LOGOUT_PATH)
  if (response.data?.code !== 'OK') {
    throw new ApiError('退出登录响应格式不正确', 'INVALID_RESPONSE')
  }
}
