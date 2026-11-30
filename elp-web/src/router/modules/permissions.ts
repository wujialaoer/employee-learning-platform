/**
 * API 固定权限代码清单（《后端API接口设计》§3.1）。
 * 路由元数据、按钮权限与后端授权使用同一份代码，禁止自造或按角色名推断。
 */
export const PERMISSIONS = {
  profileSelf: 'profile:self',
  courseLearn: 'course:learn',
  reviewCreate: 'review:create',
  quizTake: 'quiz:take',
  courseCreate: 'course:create',
  courseManageOwn: 'course:manage:own',
  courseManageAll: 'course:manage:all',
  courseAudit: 'course:audit',
  courseReplyOwn: 'course:reply:own',
  categoryManage: 'category:manage',
  reviewModerate: 'review:moderate',
  statsOwnCourses: 'stats:own-courses',
  statsAll: 'stats:all',
  quizManageOwn: 'quiz:manage:own',
  userManage: 'user:manage',
} as const

export type PermissionCode = (typeof PERMISSIONS)[keyof typeof PERMISSIONS]

export const PERMISSION_LABELS: Record<PermissionCode, string> = {
  'profile:self': '个人资料自助',
  'course:learn': '课程学习',
  'review:create': '评分与评论',
  'quiz:take': '参与测验',
  'course:create': '创建课程',
  'course:manage:own': '管理本人课程',
  'course:manage:all': '管理全部课程',
  'course:audit': '课程审核',
  'course:reply:own': '回复本人课程评论',
  'category:manage': '分类管理',
  'review:moderate': '评论处置',
  'stats:own-courses': '本人课程统计',
  'stats:all': '平台统计',
  'quiz:manage:own': '本人测验管理',
  'user:manage': '用户与账号管理',
}

export function permissionLabel(code: string): string {
  return PERMISSION_LABELS[code as PermissionCode] ?? code
}
