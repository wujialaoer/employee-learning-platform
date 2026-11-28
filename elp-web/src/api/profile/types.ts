import type { AuthUserData } from '@/api/auth/types'
import type { CurrentUserData } from '@/stores/user'

/** `GET /users/me` 的个人中心响应；在会话恢复字段上补充创建时间。 */
export interface CurrentProfileData extends CurrentUserData {
  createdAt: string
}

/** `PATCH /users/me` 请求体，只允许显示名称与当前版本。 */
export interface UpdateDisplayNamePayload {
  displayName: string
  version: number
}

/** `PATCH /users/me` 成功后的用户模型，不包含 CSRF Token。 */
export type UpdatedProfileData = AuthUserData
