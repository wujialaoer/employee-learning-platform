import type { AxiosError } from 'axios'

import { ApiError, apiClient } from '@/api/client'
import type { ApiEnvelope } from '@/api/types'

import type {
  CategoryData,
  CourseDeleteData,
  CourseDetailData,
  CourseListData,
  CourseListQuery,
  CreateCoursePayload,
  UpdateCoursePayload,
} from './types'

const COURSES_PATH = '/management/courses'
const CATEGORIES_PATH = '/categories'

export const TITLE_MIN_LENGTH = 1
export const TITLE_MAX_LENGTH = 100
export const SUMMARY_MIN_LENGTH = 1
export const SUMMARY_MAX_LENGTH = 5000
export const UUID_LENGTH = 36

export interface ManagementErrorDisplay {
  code: string
  message: string
  field?: string
}

function unwrapData<T>(envelope: ApiEnvelope<T> | undefined): T {
  const data = envelope?.data
  if (data === undefined || data === null) {
    throw new ApiError('服务端响应缺少数据字段', 'INVALID_RESPONSE')
  }
  return data
}

function fieldMessage(field: string | undefined): string | undefined {
  if (field === 'title') return '课程标题长度必须为 1～100 个字符。'
  if (field === 'summary') return '课程简介不能为空，且不能超过 5000 个字符。'
  if (field === 'categoryId') return '请选择有效且启用的课程分类。'
  if (field === 'lecturerId') return '请填写有效的讲师账号 ID。'
  return undefined
}

export function describeManagementError(error: unknown): ManagementErrorDisplay {
  if (error instanceof ApiError) {
    const field = error.errors?.[0]?.field
    if (error.code === 'VERSION_CONFLICT') {
      return { code: error.code, message: '数据已被他人修改，请重新加载最新课程后再提交。', field }
    }
    if (error.code === 'VALIDATION_ERROR' || error.code === 'INVALID_REQUEST') {
      return {
        code: error.code,
        field,
        message: fieldMessage(field) ?? '请求参数不正确，请检查后重试。',
      }
    }
    const messages: Record<string, string> = {
      UNAUTHENTICATED: '登录状态已失效，请重新登录。',
      FORBIDDEN: '当前账号没有执行该操作的权限。',
      COURSE_NOT_FOUND: '课程不存在或不可见。',
      COURSE_CONTENT_LOCKED: '课程当前状态不允许编辑。',
      COURSE_NOT_EMPTY: '草稿课程已包含章节、视频、审核、学习或互动数据，不能删除。',
      INVALID_STATE_TRANSITION: '仅空草稿课程可以删除。',
      IDEMPOTENCY_CONFLICT: '提交内容与首次请求不一致，请重新发起创建。',
      NETWORK_ERROR: '网络连接异常，请检查网络后重试。',
    }
    return { code: error.code, field, message: messages[error.code] ?? '操作未能完成，请稍后重试。' }
  }

  const axiosError = error as AxiosError
  if (axiosError?.isAxiosError) {
    if (!axiosError.response) return { code: 'NETWORK_ERROR', message: '网络连接异常，请检查网络后重试。' }
    return { code: `HTTP_${axiosError.response.status}`, message: '服务暂时无法处理该请求，请稍后重试。' }
  }
  return { code: 'UNKNOWN', message: '操作未能完成，请稍后重试。' }
}

export async function getEnabledCategories(): Promise<CategoryData[]> {
  const response = await apiClient.get<ApiEnvelope<CategoryData[]>>(CATEGORIES_PATH)
  const data = unwrapData(response.data)
  if (!Array.isArray(data)) throw new ApiError('分类响应格式不正确', 'INVALID_RESPONSE')
  return data
}

export async function listCourses(query: CourseListQuery = {}): Promise<CourseListData> {
  const params = new URLSearchParams()
  if (query.keyword?.trim()) params.set('keyword', query.keyword.trim())
  if (query.categoryId) params.set('categoryId', query.categoryId)
  if (query.lecturerId) params.set('lecturerId', query.lecturerId)
  if (query.status) params.set('status', query.status)
  if (query.submittedFrom) params.set('submittedFrom', query.submittedFrom)
  if (query.submittedTo) params.set('submittedTo', query.submittedTo)
  if (query.page) params.set('page', String(query.page))
  if (query.pageSize) params.set('pageSize', String(query.pageSize))
  const response = await apiClient.get<ApiEnvelope<CourseListData>>(COURSES_PATH, { params })
  const data = unwrapData(response.data)
  if (!data || !Array.isArray(data.items)) throw new ApiError('课程列表响应格式不正确', 'INVALID_RESPONSE')
  return data
}

export async function getCourse(courseId: string): Promise<CourseDetailData> {
  const response = await apiClient.get<ApiEnvelope<CourseDetailData>>(`${COURSES_PATH}/${courseId}`)
  const data = unwrapData(response.data)
  if (!data || typeof data.id !== 'string') throw new ApiError('课程详情响应格式不正确', 'INVALID_RESPONSE')
  return data
}

export async function createCourse(
  payload: CreateCoursePayload,
  idempotencyKey: string,
): Promise<CourseDetailData> {
  const response = await apiClient.post<ApiEnvelope<CourseDetailData>>(COURSES_PATH, payload, {
    headers: { 'Idempotency-Key': idempotencyKey },
  })
  const data = unwrapData(response.data)
  if (!data || typeof data.id !== 'string') throw new ApiError('课程创建响应格式不正确', 'INVALID_RESPONSE')
  return data
}

export async function updateCourse(
  courseId: string,
  payload: UpdateCoursePayload,
): Promise<CourseDetailData> {
  const response = await apiClient.patch<ApiEnvelope<CourseDetailData>>(
    `${COURSES_PATH}/${courseId}`,
    payload,
  )
  const data = unwrapData(response.data)
  if (!data || typeof data.id !== 'string') throw new ApiError('课程更新响应格式不正确', 'INVALID_RESPONSE')
  return data
}

export async function deleteCourse(courseId: string): Promise<CourseDeleteData> {
  const response = await apiClient.delete<ApiEnvelope<CourseDeleteData>>(
    `${COURSES_PATH}/${courseId}`,
  )
  const data = unwrapData(response.data)
  if (!data || data.deleted !== true) throw new ApiError('课程删除响应格式不正确', 'INVALID_RESPONSE')
  return data
}

export function newIdempotencyKey(): string {
  if (typeof globalThis.crypto?.randomUUID === 'function') return globalThis.crypto.randomUUID()
  return `course-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

/** 提交课程审核（API §9.5）：讲师提交 DRAFT/REJECTED，管理员可重新提交 OFFLINE。 */
export async function submitCourse(
  courseId: string,
  version: number,
  idempotencyKey: string,
): Promise<CourseDetailData> {
  const response = await apiClient.post<ApiEnvelope<CourseDetailData>>(
    `${COURSES_PATH}/${courseId}/submit`,
    { version },
    { headers: { 'Idempotency-Key': idempotencyKey } },
  )
  const data = unwrapData(response.data)
  if (!data || typeof data.id !== 'string') {
    throw new ApiError('提交审核响应格式不正确', 'INVALID_RESPONSE')
  }
  return data
}
