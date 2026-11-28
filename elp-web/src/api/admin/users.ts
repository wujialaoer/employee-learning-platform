import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'
import type { AccountStatus } from '@/api/auth/types'

export type RoleCode = 'admin' | 'lecturer' | 'employee'

export interface ManagedRole {
  code: RoleCode
  name: string
}

export interface ManagedUser {
  id: string
  username: string
  displayName: string
  status: AccountStatus
  roles: ManagedRole[]
  permissions: string[]
  mustChangePassword: boolean
  version: number
  createdAt: string
  lastLoginAt: string | null
}

export interface UserReference {
  id: string
  displayName: string
}

export interface UserOperationLog {
  id: string
  operator: UserReference
  targetUser: UserReference
  action: string
  detail: Record<string, unknown>
  createdAt: string
}

export interface ManagedUserDetail extends ManagedUser {
  recentOperations: UserOperationLog[]
}

export interface PageData<T> {
  items: T[]
  total: number
  page: number
  pageSize: number
  totalPages: number
}

export type ManagedUserListData = PageData<ManagedUser>

export interface ManagedUserListQuery {
  keyword?: string
  roleCode?: RoleCode
  status?: AccountStatus
  page?: number
  pageSize?: number
}

export interface CreateUserPayload {
  username: string
  displayName: string
  roleCodes: RoleCode[]
  temporaryPassword: string
}

export interface UpdateManagedUserPayload {
  displayName: string
  version: number
}

export interface AssignRolesPayload {
  roleCodes: RoleCode[]
  version: number
}

export interface UpdateUserStatusPayload {
  status: AccountStatus
  reason?: string
  version: number
}

export interface ResetUserPasswordPayload {
  temporaryPassword: string
}

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

function queryString(params: Record<string, string | number | undefined>): URLSearchParams {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') query.set(key, String(value))
  }
  return query
}

function userPath(userId: string): string {
  return `/admin/users/${encodeURIComponent(userId)}`
}

export async function getManagedRoles(): Promise<ManagedRole[]> {
  const response = await apiClient.get<ApiEnvelope<{ items: ManagedRole[] }>>('/roles')
  const data = unwrapData(response.data)
  if (!Array.isArray(data.items)) throw new ApiError('角色响应格式不正确', 'INVALID_RESPONSE')
  return data.items
}

export async function getManagedUsers(
  query: ManagedUserListQuery = {},
): Promise<PageData<ManagedUser>> {
  const response = await apiClient.get<ApiEnvelope<PageData<ManagedUser>>>(
    '/admin/users',
    { params: queryString({ ...query }) },
  )
  return unwrapData(response.data)
}

export async function getManagedUser(userId: string): Promise<ManagedUserDetail> {
  const response = await apiClient.get<ApiEnvelope<ManagedUserDetail>>(userPath(userId))
  return unwrapData(response.data)
}

export async function createManagedUser(payload: CreateUserPayload): Promise<ManagedUser> {
  const response = await apiClient.post<ApiEnvelope<ManagedUser>>('/admin/users', payload)
  return unwrapData(response.data)
}

export async function updateManagedUser(
  userId: string,
  payload: UpdateManagedUserPayload,
): Promise<ManagedUser> {
  const response = await apiClient.patch<ApiEnvelope<ManagedUser>>(userPath(userId), payload)
  return unwrapData(response.data)
}

export async function assignManagedUserRoles(
  userId: string,
  payload: AssignRolesPayload,
): Promise<ManagedUser> {
  const response = await apiClient.put<ApiEnvelope<ManagedUser>>(`${userPath(userId)}/roles`, payload)
  return unwrapData(response.data)
}

export async function updateManagedUserStatus(
  userId: string,
  payload: UpdateUserStatusPayload,
): Promise<ManagedUser> {
  const response = await apiClient.patch<ApiEnvelope<ManagedUser>>(`${userPath(userId)}/status`, payload)
  return unwrapData(response.data)
}

export async function resetManagedUserPassword(
  userId: string,
  payload: ResetUserPasswordPayload,
  idempotencyKey: string,
): Promise<{ reset: true }> {
  const response = await apiClient.post<ApiEnvelope<{ reset: true }>>(
    `${userPath(userId)}/password-reset`,
    payload,
    { headers: { 'Idempotency-Key': idempotencyKey } },
  )
  return unwrapData(response.data)
}

export async function getManagedUserOperationLogs(
  userId: string,
  query: { page?: number; pageSize?: number } = {},
): Promise<PageData<UserOperationLog>> {
  const response = await apiClient.get<ApiEnvelope<PageData<UserOperationLog>>>(
    `${userPath(userId)}/operation-logs`,
    { params: queryString({ ...query }) },
  )
  return unwrapData(response.data)
}

/** 每次打开重置弹窗时生成新键；失败后由用户重新确认，绝不自动复用或重放。 */
export function newPasswordResetKey(): string {
  if (typeof globalThis.crypto?.randomUUID === 'function') return globalThis.crypto.randomUUID()
  return `user-password-reset-${Date.now()}-${Math.random().toString(16).slice(2)}`
}
