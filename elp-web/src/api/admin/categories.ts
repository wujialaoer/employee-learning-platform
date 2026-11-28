import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'
import type { CategoryData } from '@/api/management/types'

export interface CreateCategoryPayload {
  name: string
  sortOrder: number
  enabled: boolean
}

export type UpdateCategoryPayload = CreateCategoryPayload & { version: number }

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

export async function getAdminCategories(): Promise<CategoryData[]> {
  const response = await apiClient.get<ApiEnvelope<CategoryData[]>>('/admin/categories')
  const data = unwrapData(response.data)
  if (!Array.isArray(data)) throw new ApiError('分类响应格式不正确', 'INVALID_RESPONSE')
  return data
}

export async function createCategory(payload: CreateCategoryPayload): Promise<CategoryData> {
  const response = await apiClient.post<ApiEnvelope<CategoryData>>('/admin/categories', payload)
  return unwrapData(response.data)
}

export async function updateCategory(
  categoryId: string,
  payload: UpdateCategoryPayload,
): Promise<CategoryData> {
  const response = await apiClient.patch<ApiEnvelope<CategoryData>>(`/admin/categories/${categoryId}`, payload)
  return unwrapData(response.data)
}
