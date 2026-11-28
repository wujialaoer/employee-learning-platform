import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

import type {
  CurrentProfileData,
  UpdateDisplayNamePayload,
  UpdatedProfileData,
} from './types'

export const DISPLAY_NAME_MIN_LENGTH = 1
export const DISPLAY_NAME_MAX_LENGTH = 64

const ME_PATH = '/users/me'

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

function isProfileData(value: unknown): value is CurrentProfileData {
  if (!value || typeof value !== 'object') return false
  const data = value as Partial<CurrentProfileData>
  return (
    typeof data.id === 'string' &&
    typeof data.username === 'string' &&
    typeof data.displayName === 'string' &&
    typeof data.createdAt === 'string' &&
    typeof data.csrfToken === 'string' &&
    data.csrfToken.length > 0 &&
    typeof data.sessionExpiresAt === 'string' &&
    typeof data.homePath === 'string' &&
    typeof data.version === 'number' &&
    Array.isArray(data.roles) &&
    Array.isArray(data.permissions)
  )
}

function isUpdatedProfile(value: unknown): value is UpdatedProfileData {
  if (!value || typeof value !== 'object') return false
  const data = value as Partial<UpdatedProfileData>
  return (
    typeof data.id === 'string' &&
    typeof data.displayName === 'string' &&
    typeof data.version === 'number' &&
    Array.isArray(data.roles) &&
    Array.isArray(data.permissions)
  )
}

/** 读取个人资料与会话恢复字段；令牌同步由页面在取得响应后一次性完成。 */
export async function fetchCurrentProfile(): Promise<CurrentProfileData> {
  const response = await apiClient.get<ApiEnvelope<CurrentProfileData>>(ME_PATH)
  const data = unwrapData(response.data)
  if (!isProfileData(data)) {
    throw new ApiError('个人资料响应格式不正确', 'INVALID_RESPONSE')
  }
  return data
}

/** 只提交显示名称和当前版本；不自动重试或覆盖版本冲突。 */
export async function updateDisplayName(
  payload: UpdateDisplayNamePayload,
): Promise<UpdatedProfileData> {
  const response = await apiClient.patch<ApiEnvelope<UpdatedProfileData>>(ME_PATH, {
    displayName: payload.displayName.trim(),
    version: payload.version,
  })
  const data = unwrapData(response.data)
  if (!isUpdatedProfile(data)) {
    throw new ApiError('个人资料更新响应格式不正确', 'INVALID_RESPONSE')
  }
  return data
}
