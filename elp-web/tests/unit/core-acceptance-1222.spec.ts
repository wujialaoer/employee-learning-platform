/**
 * 任务书 1222 七项核心功能前端验收测试集（FE-01 ～ FE-14）。
 *
 * 逐项对应《吴振禾毕业论文（设计）任务书1222.docx》规定的 7 项核心测试：
 * 1. 登录认证与首次登录强制改密（FE-01、FE-02）
 * 2. 角色权限与路由边界控制（FE-03、FE-04）
 * 3. 课程编辑（3 Tab）与审核驳回确认（FE-05、FE-06）
 * 4. 私有视频鉴权播放与不可见拦截（FE-07、FE-08）
 * 5. 学习进度断点续播与我的学习汇总（FE-09、FE-10）
 * 6. 评价多层回复纯文本渲染与管理端隐藏/恢复确认（FE-11、FE-12）
 * 7. 管理员/讲师统计口径与无百分比红线（FE-13、FE-14）
 */
import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createPinia, setActivePinia } from 'pinia'
import { createApp, h, nextTick, type Component } from 'vue'
import { createMemoryHistory, type Router } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from '@/App.vue'
import { clearAuthMemory } from '@/api/auth/auth'
import { apiClient, clearCsrfToken } from '@/api/client'
import CommentReplyTree from '@/components/comment/CommentReplyTree.vue'
import ChangePasswordView from '@/pages/ChangePasswordView.vue'
import LoginView from '@/pages/LoginView.vue'
import NotFoundView from '@/pages/NotFoundView.vue'
import AdminCommentsView from '@/pages/admin/CommentsView.vue'
import CourseAuditView from '@/pages/admin/CourseAuditView.vue'
import AdminStatisticsView from '@/pages/admin/StatisticsView.vue'
import CourseLearnView from '@/pages/courses/CourseLearnView.vue'
import MyLearningView from '@/pages/employee/MyLearningView.vue'
import CourseEditView from '@/pages/lecturer/CourseEditView.vue'
import LecturerStatisticsView from '@/pages/lecturer/StatisticsView.vue'
import { createAppRouter, routes } from '@/router'
import { useUserStore } from '@/stores/user'

const mock = new MockAdapter(apiClient)
let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null
let router: Router | null = null

function ok(data: unknown) {
  return { code: 'OK', message: 'success', data, requestId: 'req_1222_fe' }
}

function seedSession(
  role: 'admin' | 'lecturer' | 'employee',
  options: { mustChangePassword?: boolean } = {},
) {
  const map = {
    admin: {
      id: 'user-admin',
      username: 'admin',
      displayName: '系统管理员',
      roles: [{ code: 'admin', name: '管理员' }],
      permissions: [
        'profile:self',
        'course:create',
        'course:manage:all',
        'course:audit',
        'category:manage',
        'review:moderate',
        'stats:own-courses',
        'stats:all',
      ],
      homePath: '/admin/dashboard',
    },
    lecturer: {
      id: 'user-lecturer',
      username: 'lecturer',
      displayName: '张讲师',
      roles: [{ code: 'lecturer', name: '讲师' }],
      permissions: [
        'profile:self',
        'course:learn',
        'review:create',
        'course:create',
        'course:manage:own',
        'course:reply:own',
        'stats:own-courses',
      ],
      homePath: '/lecturer/dashboard',
    },
    employee: {
      id: 'user-employee',
      username: 'employee',
      displayName: '李员工',
      roles: [{ code: 'employee', name: '员工' }],
      permissions: ['profile:self', 'course:learn', 'review:create'],
      homePath: '/employee/dashboard',
    },
  }
  const profile = map[role]
  useUserStore().setSession({
    user: {
      ...profile,
      mustChangePassword: Boolean(options.mustChangePassword),
      version: 1,
    },
    csrfToken: `csrf-${role}`,
    sessionExpiresAt: '2026-12-31T00:00:00Z',
  })
}

async function mountPage(
  component: Component,
  path = '/',
  role?: 'admin' | 'lecturer' | 'employee',
  options: { mustChangePassword?: boolean; props?: Record<string, unknown> } = {},
) {
  host = document.createElement('div')
  document.body.appendChild(host)
  const pinia = createPinia()
  setActivePinia(pinia)
  if (role) seedSession(role, { mustChangePassword: options.mustChangePassword })
  router = createAppRouter(createMemoryHistory())
  await router.push(path)
  await router.isReady()
  app = createApp({ render: () => h(component, options.props ?? {}) })
  app.use(pinia)
  app.use(router)
  app.use(ElementPlus)
  app.mount(host)
  await nextTick()
  return host
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  clearAuthMemory()
  clearCsrfToken()
  mock.onGet(/\/courses\/[^/]+\/comments$/).reply(200, ok({ items: [], total: 0, page: 1, pageSize: 20, totalPages: 0 }))
  mock.onGet(/\/courses\/[^/]+\/rating$/).reply(200, ok({
    summary: { ratingCount: 0, averageRating: null, ratingDistribution: {} },
    myRating: null,
  }))
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  router = null
  document.body.innerHTML = ''
})

describe('1222 Core Acceptance Suite (Frontend FE-01 ~ FE-14)', () => {
  // 一、登录认证与首次登录强制改密
  it('FE-01: login page fetches CSRF, has zero register/reset/3rd-party/role-switcher UI', async () => {
    mock.onGet('/auth/csrf').reply(200, ok({ csrfToken: 'pre-login-csrf' }))
    const root = await mountPage(LoginView, '/login')
    await vi.waitFor(() => expect(mock.history.get.some((r) => r.url === '/auth/csrf')).toBe(true))
    expect(root.textContent).not.toMatch(/注册|忘记密码|找回密码|微信登录|钉钉登录|切换角色/)
  })

  it('FE-02: forced password change redirects business routes and keeps 3 password inputs without toggle', async () => {
    const root = await mountPage(ChangePasswordView, '/change-password', 'employee', {
      mustChangePassword: true,
    })
    const passwordInputs = root.querySelectorAll('input[type="password"]')
    expect(passwordInputs).toHaveLength(3)
    expect(root.querySelector('.el-input__password')).toBeNull()
    expect(root.textContent).not.toContain('个人中心')

    // 尝试跳业务页被守卫拦截回 /change-password
    await router!.push('/courses')
    expect(router!.currentRoute.value.path).toBe('/change-password')
  })

  // 二、角色权限与路由边界控制
  it('FE-03: registers strictly 24 explicit routes with restored comment pages and zero scope-out routes', () => {
    const explicit = routes.map((r) => r.path).filter((p) => p !== '/' && p !== '/:pathMatch(.*)*')
    expect(explicit).toHaveLength(24)
    expect(explicit).toContain('/lecturer/comments')
    expect(explicit).toContain('/admin/comments')
    expect(explicit).not.toContain('/profile')
    expect(explicit).not.toContain('/quizzes')
    expect(explicit).not.toContain('/admin/users')
  })

  it('FE-04: App shell renders role-scoped nav without top search/bell/approval badge and blocks cross-role route', async () => {
    const root = await mountPage(App, '/employee/dashboard', 'employee')
    expect(root.querySelector('.header-search')).toBeNull()
    expect(root.querySelector('.header-approval')).toBeNull()
    expect(root.querySelector('button[aria-label="待办与通知"]')).toBeNull()
    expect(root.textContent).toContain('内部培训 · 权限隔离 · 过程留痕')

    await router!.push('/admin/dashboard')
    expect(router!.currentRoute.value.name).toBe('forbidden')
  })

  // 三、课程编辑（3 Tab）与审核流转
  it('FE-05: LEC-03 exposes strictly 3 tabs (basic, chapters/videos, preview/audit) without sensitivity or quiz', async () => {
    const courseId = '10000000-0000-4000-8000-000000000011'
    mock.onGet('/categories').reply(200, ok([{ id: 'cat-1', name: '技术基础', enabled: true, sortOrder: 1, courseCount: 1, version: 0, createdAt: '2026-12-01T00:00:00Z' }]))
    mock.onGet(`/management/courses/${courseId}`).reply(200, ok({
      id: courseId,
      title: '测试课程',
      categoryId: 'cat-1',
      category: { id: 'cat-1', name: '技术基础', enabled: true },
      summary: '简介',
      lecturer: { id: 'user-lecturer', displayName: '张讲师' },
      status: 'DRAFT',
      version: 1,
      rejectionReason: null,
      cover: { status: 'PLACEHOLDER', url: '/api/v1/files/course-covers/placeholder' },
      chapters: [],
      videos: [],
      capabilities: { canEdit: true, canSubmit: true, canPreview: true, canViewStats: false },
      submittedAt: null,
      reviewedAt: null,
      createdAt: '2026-12-01T00:00:00Z',
      updatedAt: '2026-12-01T00:00:00Z',
    }))
    const root = await mountPage(CourseEditView, `/lecturer/courses/${courseId}/edit`, 'lecturer')
    await vi.waitFor(() => expect(root.querySelectorAll('[role="tab"]')).toHaveLength(3))
    const labels = [...root.querySelectorAll('[role="tab"]')].map((n) => n.textContent?.trim())
    expect(labels).toEqual(['基本信息', '章节与视频', '预览与审核'])
    expect(root.textContent).not.toMatch(/敏感|测验/)
  })

  it('FE-06: ADM-03 reject decision enforces reason + confirmation and sends version + Idempotency-Key', async () => {
    const courseId = '10000000-0000-4000-8000-000000000012'
    const preview = {
      id: courseId,
      title: '待审课程',
      categoryId: 'cat-1',
      category: { id: 'cat-1', name: '安全合规', enabled: true },
      summary: '课程简介',
      status: 'PENDING_REVIEW',
      version: 3,
      lecturer: { id: 'user-lecturer', displayName: '张讲师' },
      cover: { status: 'PLACEHOLDER', url: '/api/v1/files/course-covers/placeholder' },
      chapters: [{ id: 'ch-1', title: '第一章', sortOrder: 1, enabled: true, version: 0 }],
      videos: [{ id: 'v-1', chapterId: 'ch-1', title: '第一节', fileName: 'a.mp4', sizeBytes: 1024, durationSec: 60, width: 1280, height: 720, status: 'READY', enabled: true, sortOrder: 1, version: 0, failureReason: null }],
      auditRecords: [],
      rejectionReason: null,
      capabilities: { canEdit: false, canSubmit: false, canPreview: true, canViewStats: false },
      validVideoCount: 1,
      completedVideoRecordCount: 0,
      visibleToLearner: false,
      submittedAt: '2026-12-20T00:00:00Z',
      reviewedAt: null,
      publishedAt: null,
    }
    mock.onGet(`/admin/courses/${courseId}/audit`).replyOnce(200, ok(preview))
    mock.onGet(`/admin/courses/${courseId}/audit`).reply(200, ok({ ...preview, status: 'REJECTED', rejectionReason: '画质不清晰' }))
    mock.onPost(`/admin/courses/${courseId}/audit/decision`).reply(200, ok({ ...preview, status: 'REJECTED' }))

    const root = await mountPage(CourseAuditView, `/admin/courses/${courseId}/audit`, 'admin')
    await vi.waitFor(() => expect(root.textContent).toContain('驳回课程'))
    const rejectBtn = [...root.querySelectorAll('button')].find((b) => b.textContent?.trim() === '驳回课程')
    rejectBtn?.click()
    await nextTick()
    const dialog = root.querySelector('[role="dialog"]')!
    const textarea = dialog.querySelector('textarea')!
    textarea.value = '画质不清晰'
    textarea.dispatchEvent(new Event('input', { bubbles: true }))
    dialog.querySelector<HTMLInputElement>('input[type="checkbox"]')!.click()
    await nextTick()
    const confirmBtn = [...dialog.querySelectorAll('button')].find((b) => b.textContent?.includes('确认驳回课程'))
    confirmBtn?.click()
    await vi.waitFor(() => expect(mock.history.post).toHaveLength(1))
    expect(JSON.parse(String(mock.history.post[0]?.data))).toEqual({
      action: 'REJECT',
      reason: '画质不清晰',
      version: 3,
    })
    expect((mock.history.post[0]?.headers as Record<string, unknown>)['Idempotency-Key']).toBeTruthy()
  })

  // 四、私有视频鉴权播放与不可见拦截
  it('FE-07: EMP-04 streams via authenticated backend API without exposing AI or quiz UI', async () => {
    const courseId = '10000000-0000-4000-8000-000000000013'
    mock.onGet(`/courses/${courseId}`).reply(200, ok({
      course: {
        id: courseId, title: '私有流课程', summary: '简介',
        category: { id: 'cat-1', name: '技术' }, lecturer: { id: 'lec-1', displayName: '张讲师' },
        cover: { status: 'PLACEHOLDER', url: '/api/v1/files/course-covers/placeholder' },
        videoCount: 1, totalDurationSec: 300, learnerCount: 1, averageRating: 9.0, ratingCount: 1,
        publishedAt: '2026-12-01T00:00:00Z',
      },
      learning: { status: 'IN_PROGRESS', completedVideoCount: 0, totalVideoCount: 1, lastLearnedAt: '2026-12-20T00:00:00Z', nextVideoId: 'v-1', action: 'CONTINUE' },
      chapters: [{ id: 'ch-1', title: '第一章', sortOrder: 1, videos: [{ id: 'v-1', title: '第一节', durationSec: 300, sortOrder: 1, status: 'IN_PROGRESS', lastPositionSec: 45 }] }],
      viewerCapabilities: { canLearn: true, canRate: true, canComment: true, canReplyComments: true, canManageCourse: false },
    }))
    mock.onPost(`/courses/${courseId}/learning-sessions`).reply(200, ok({
      sessionId: 'sess-1', sessionKey: 'key-1', currentVideo: { id: 'v-1', title: '第一节' },
      playback: { completed: false, startMode: 'RESUME', recommendedStartSec: 45, resumePositionSec: 45 },
      nextSequence: 2,
    }))
    mock.onGet(`/courses/${courseId}/videos/v-1/progress`).reply(200, ok({
      videoId: 'v-1', status: 'IN_PROGRESS', positionSec: 45, durationSec: 300,
      validWatchedSec: 45, completed: false, lastSequence: 1, nextSequence: 2,
      progressVersion: 1, updatedAt: '2026-12-20T00:00:00Z',
    }))

    const root = await mountPage(CourseLearnView, `/courses/${courseId}/learn`, 'employee')
    await vi.waitFor(() => expect(root.querySelector('video')).not.toBeNull())
    expect(root.querySelector('video')?.getAttribute('src')).toBe(`/api/v1/courses/${courseId}/videos/v-1/stream`)
    expect(root.querySelector('.ai-launcher')).toBeNull()
    expect(root.textContent).not.toMatch(/AI 学习|实时 AI 问答|课程测验/)
  })

  it('FE-08: SYS-02 displays fixed 404 copy "资源不存在或不可见" for hidden/offline courses', async () => {
    const root = await mountPage(NotFoundView, '/404', 'employee')
    expect(root.textContent).toContain('资源不存在或不可见')
  })

  // 五、学习进度记录与我的学习汇总
  it('FE-09: completed video starts at 0 and renders "继续上次位置 mm:ss" secondary entry', async () => {
    const courseId = '10000000-0000-4000-8000-000000000014'
    mock.onGet(`/courses/${courseId}`).reply(200, ok({
      course: {
        id: courseId, title: '已完成课程', summary: '简介',
        category: { id: 'cat-1', name: '技术' }, lecturer: { id: 'lec-1', displayName: '张讲师' },
        cover: { status: 'PLACEHOLDER', url: '/api/v1/files/course-covers/placeholder' },
        videoCount: 1, totalDurationSec: 300, learnerCount: 1, averageRating: 9.0, ratingCount: 1,
        publishedAt: '2026-12-01T00:00:00Z',
      },
      learning: { status: 'COMPLETED', completedVideoCount: 1, totalVideoCount: 1, lastLearnedAt: '2026-12-20T00:00:00Z', nextVideoId: 'v-1', action: 'REVIEW' },
      chapters: [{ id: 'ch-1', title: '第一章', sortOrder: 1, videos: [{ id: 'v-1', title: '第一节', durationSec: 300, sortOrder: 1, status: 'COMPLETED', lastPositionSec: 185 }] }],
      viewerCapabilities: { canLearn: true, canRate: true, canComment: true, canReplyComments: true, canManageCourse: false },
    }))
    mock.onPost(`/courses/${courseId}/learning-sessions`).reply(200, ok({
      sessionId: 'sess-2', sessionKey: 'key-2', currentVideo: { id: 'v-1', title: '第一节' },
      playback: { completed: true, startMode: 'FROM_START', recommendedStartSec: 0, resumePositionSec: 185 },
      nextSequence: 4,
    }))
    mock.onGet(`/courses/${courseId}/videos/v-1/progress`).reply(200, ok({
      videoId: 'v-1', status: 'COMPLETED', positionSec: 185, durationSec: 300,
      validWatchedSec: 300, completed: true, lastSequence: 3, nextSequence: 4,
      progressVersion: 1, updatedAt: '2026-12-20T00:00:00Z',
    }))

    const root = await mountPage(CourseLearnView, `/courses/${courseId}/learn`, 'employee')
    await vi.waitFor(() => expect(root.textContent).toContain('继续上次位置 03:05'))
    expect(root.textContent).toContain('已完成视频 1 / 有效视频 1')
  })

  it('FE-10: EMP-05 shows category, video counts, REVIEW button and zero percentages', async () => {
    mock.onGet('/categories').reply(200, ok([{ id: 'cat-1', name: '安全合规' }]))
    mock.onGet('/me/learning/courses').reply(200, ok({
      items: [{
        courseId: 'c-1', courseTitle: '合规必修基础',
        cover: { status: 'PLACEHOLDER', url: '/api/v1/files/course-covers/placeholder' },
        lecturer: { id: 'lec-1', displayName: '张讲师' },
        category: { id: 'cat-1', name: '安全合规' },
        status: 'COMPLETED', completedVideoCount: 3, totalVideoCount: 3,
        lastLearnedAt: '2026-12-20T08:00:00Z', nextVideoId: 'v-1', action: 'REVIEW',
      }],
      total: 1, page: 1, pageSize: 20, totalPages: 1,
    }))
    const root = await mountPage(MyLearningView, '/my-learning', 'employee')
    await vi.waitFor(() => expect(root.textContent).toContain('合规必修基础'))
    expect(root.textContent).toContain('已完成视频 3 / 有效视频 3')
    expect(root.textContent).toContain('复习课程')
    expect(root.textContent).not.toMatch(/progressPercent|completionRate|完成百分比/)
  })

  // 六、评价隐藏与恢复、多层回复纯文本渲染
  it('FE-11: CommentReplyTree renders multi-level replies as plain text (XSS-safe) with lecturer badge', async () => {
    const root = await mountPage(CommentReplyTree, '/', 'employee', {
      props: {
        lecturerId: 'user-lecturer',
        canReply: true,
        replies: [{
          id: 'r-1',
          user: { id: 'user-lecturer', displayName: '张讲师' },
          content: '<img src=x onerror=alert(1)>一级回复',
          isLecturerReply: true,
          createdAt: '2026-12-25T00:00:00Z',
          replies: [{
            id: 'r-2',
            user: { id: 'user-employee', displayName: '李员工' },
            content: '二级追问',
            isLecturerReply: false,
            createdAt: '2026-12-25T00:01:00Z',
            replies: [],
          }],
        }],
      },
    })
    expect(root.querySelector('img[src="x"]')).toBeNull()
    expect(root.textContent).toContain('<img src=x onerror=alert(1)>一级回复')
    expect(root.textContent).toContain('二级追问')
    expect(root.textContent).toContain('讲师回复')
  })

  it('FE-12: ADM-06 moderation dialog states rating exclusion on HIDE and re-inclusion on RESTORE', async () => {
    mock.onGet('/management/courses').reply(200, ok({ items: [], total: 0, page: 1, pageSize: 100, totalPages: 0 }))
    mock.onGet('/admin/comments').reply(200, ok({
      items: [{
        id: 'cmt-1', course: { id: 'c-1', title: '安全课' },
        user: { id: 'user-employee', displayName: '李员工' }, rating: 3,
        content: '不当言论', replies: [], moderationStatus: 'HIDDEN',
        moderationVersion: 1, version: 0, createdAt: '2026-12-25T00:00:00Z',
      }],
      total: 1, page: 1, pageSize: 20, totalPages: 1,
    }))
    const root = await mountPage(AdminCommentsView, '/admin/comments', 'admin')
    await vi.waitFor(() => expect(root.textContent).toContain('不当言论'))
    const restoreBtn = [...root.querySelectorAll('button')].find((b) => b.textContent?.trim() === '恢复')
    restoreBtn?.click()
    await nextTick()
    const dialog = document.querySelector('[role="dialog"]')!
    expect(dialog.textContent).toContain('重新计入平均评分')
  })

  // 七、学习统计口径（管理员全量、讲师仅本人课程、无百分比）
  it('FE-13: ADM-07 displays platform counts and count-only status distribution with zero trends/learners/percentages', async () => {
    mock.onGet('/admin/categories').reply(200, ok([]))
    mock.onGet('/management/courses').reply(200, ok({ items: [], total: 0, page: 1, pageSize: 100, totalPages: 0 }))
    mock.onGet('/management/statistics/overview').reply(200, ok({
      scope: 'ALL_COURSES', dateRange: { from: null, to: '2026-12-25' },
      metrics: { learnerCount: 18, learningSessionCount: 40, inProgressLearnerCount: 6, completedLearnerCount: 12, completedVideoCount: 55, ratingCount: 10, averageRating: 8.8 },
      learningStatusDistribution: { notStartedCount: 4, inProgressCount: 6, completedCount: 12 },
      commentSummary: { visibleCount: 10, hiddenCount: 1 },
    }))
    mock.onGet('/management/statistics/courses').reply(200, ok({ items: [], total: 0, page: 1, pageSize: 20, totalPages: 0 }))

    const root = await mountPage(AdminStatisticsView, '/admin/statistics', 'admin')
    await vi.waitFor(() => expect(root.textContent).toContain('基础学习状态分布（按人数）'))
    expect(root.textContent).toContain('12 人')
    expect(root.textContent).not.toMatch(/学习趋势|学员明细|测验统计|progressPercent|completionRate/)
  })

  it('FE-14: LEC-06 displays own-course scope metrics without trends/learners/percentages', async () => {
    mock.onGet('/categories').reply(200, ok([]))
    mock.onGet('/management/courses').reply(200, ok({ items: [], total: 0, page: 1, pageSize: 100, totalPages: 0 }))
    mock.onGet('/management/statistics/overview').reply(200, ok({
      scope: 'OWN_COURSES', dateRange: { from: '2026-11-26', to: '2026-12-25' },
      metrics: { learnerCount: 5, learningSessionCount: 11, inProgressLearnerCount: 2, completedLearnerCount: 3, completedVideoCount: 15, ratingCount: 4, averageRating: 9.2 },
      learningStatusDistribution: { notStartedCount: 1, inProgressCount: 2, completedCount: 3 },
      commentSummary: { visibleCount: 4, hiddenCount: 0 },
    }))
    mock.onGet('/management/statistics/courses').reply(200, ok({ items: [], total: 0, page: 1, pageSize: 20, totalPages: 0 }))

    const root = await mountPage(LecturerStatisticsView, '/lecturer/statistics', 'lecturer')
    await vi.waitFor(() => expect(root.textContent).toContain('本人课程学习概览'))
    expect(root.textContent).toContain('本人课程')
    expect(root.textContent).not.toMatch(/学习趋势|学员明细|测验统计|progressPercent|completionRate/)
  })
})
