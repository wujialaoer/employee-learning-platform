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
