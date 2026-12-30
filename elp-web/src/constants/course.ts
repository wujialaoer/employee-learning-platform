import type { AuditAction, CourseStatus } from '@/api/management/types'

export type CourseStatusTagType = 'info' | 'warning' | 'success' | 'danger'

/** 课程状态统一中文标签。 */
export const COURSE_STATUS_LABELS: Record<CourseStatus, string> = {
  DRAFT: '草稿',
  PENDING_REVIEW: '待审核',
  PUBLISHED: '已发布',
  REJECTED: '已驳回',
  OFFLINE: '已下架',
}

/** 课程状态统一 Element Plus Tag 语义色。 */
export const COURSE_STATUS_TAG_TYPES: Record<CourseStatus, CourseStatusTagType> = {
  DRAFT: 'info',
  PENDING_REVIEW: 'warning',
  PUBLISHED: 'success',
  REJECTED: 'danger',
  OFFLINE: 'info',
}

/** 课程审核/变更动作统一中文标签。 */
export const AUDIT_ACTION_LABELS: Record<AuditAction, string> = {
  SUBMIT: '提交审核',
  APPROVE: '审核通过',
  REJECT: '审核驳回',
  OFFLINE: '下架',
  REPUBLISH: '重新上架',
  EDIT: '下架编辑',
}

export function courseStatusLabel(status: CourseStatus): string {
  return COURSE_STATUS_LABELS[status]
}

export function courseStatusTagType(status: CourseStatus): CourseStatusTagType {
  return COURSE_STATUS_TAG_TYPES[status]
}

export function auditActionLabel(action: AuditAction): string {
  return AUDIT_ACTION_LABELS[action]
}
