import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createApp, h, nextTick } from 'vue'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import { decideCourseAudit, submitOfflineCourse } from '@/api/admin/course-audit'
import type { CourseDetailData } from '@/api/management/types'
import AllCoursesView from '@/pages/admin/AllCoursesView.vue'
import CategoriesView from '@/pages/admin/CategoriesView.vue'
import CourseAuditView from '@/pages/admin/CourseAuditView.vue'

const mock = new MockAdapter(apiClient)
const AUDIT_URL = '/admin/courses/course-1/audit'
const DECISION_URL = '/admin/courses/course-1/audit/decision'
const STATUS_URL = '/admin/courses/course-1/status'
const COURSES_URL = '/management/courses'
const ADMIN_CATEGORIES_URL = '/admin/categories'
const PREVIEW = {
  id: 'course-1',
  title: '审核课程',
  categoryId: 'category-1',
  category: { id: 'category-1', name: '技术', enabled: true },
  summary: '课程简介',
  status: 'PENDING_REVIEW',
  version: 2,
  lecturer: { id: 'lecturer-1', displayName: '讲师' },
  cover: { status: 'PLACEHOLDER', url: null },
  chapters: [{ id: 'chapter-1', title: '第一章', sortOrder: 1, enabled: true, version: 0 }],
  videos: [{
    id: 'video-1', chapterId: 'chapter-1', title: '视频', fileName: 'video.mp4', sizeBytes: 1024,
    durationSec: 600, width: 1280, height: 720, status: 'READY', enabled: true, sortOrder: 1,
    version: 0, failureReason: null,
  }],
  auditRecords: [],
  rejectionReason: null,
  capabilities: { canEdit: false, canSubmit: true, canPreview: true, canViewStats: true },
  validVideoCount: 1,
  completedVideoRecordCount: 0,
  visibleToLearner: false,
  submittedAt: '2026-11-28T00:00:00Z',
  reviewedAt: null,
  publishedAt: null,
} as const
const DETAIL: CourseDetailData = {
  id: PREVIEW.id,
  title: PREVIEW.title,
  categoryId: PREVIEW.categoryId,
  category: { ...PREVIEW.category },
  summary: PREVIEW.summary,
  status: PREVIEW.status,
  version: PREVIEW.version,
  lecturer: { ...PREVIEW.lecturer },
  cover: { ...PREVIEW.cover },
  chapters: PREVIEW.chapters.map((chapter) => ({ ...chapter })),
  videos: PREVIEW.videos.map((video) => ({ ...video })),
  rejectionReason: PREVIEW.rejectionReason,
  capabilities: { ...PREVIEW.capabilities },
  submittedAt: PREVIEW.submittedAt,
  reviewedAt: PREVIEW.reviewedAt,
  createdAt: '2026-11-27T00:00:00Z',
  updatedAt: '2026-11-28T00:00:00Z',
}
const COURSE = {
  courseId: 'course-1', courseTitle: '审核课程', status: 'PUBLISHED',
  category: { id: 'category-1', name: '技术', enabled: true },
  lecturer: { id: 'lecturer-1', displayName: '讲师' }, cover: { status: 'PLACEHOLDER', url: null },
  validVideoCount: 1, completedVideoRecordCount: 0, learnerCount: 2,
  submittedAt: '2026-11-28T00:00:00Z', reviewedAt: '2026-11-28T00:00:00Z', rejectionReason: null,
  version: 2, updatedAt: '2026-11-28T00:00:00Z',
  capabilities: { canEdit: false, canSubmit: true, canPreview: true, canViewStats: true },
}
const CATEGORY = {
  id: 'category-1', name: '技术', sortOrder: 10, enabled: true, courseCount: 2, version: 3,
  createdAt: '2026-11-28T00:00:00Z',
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null
let router: ReturnType<typeof createRouter> | null = null

async function mount(component: unknown, path = '/'): Promise<HTMLElement> {
  host = document.createElement('div')
  document.body.appendChild(host)
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { render: () => h('div') } },
      { path: '/admin/courses/:courseId/audit', component: { render: () => h('div') } },
    ],
  })
  await router.push(path)
  await router.isReady()
  app = createApp({ render: () => h(component as never) })
  app.use(ElementPlus)
  app.use(createPinia())
  app.use(router)
  app.mount(host)
  return host
}

async function until(check: () => boolean, describeState: () => string): Promise<void> {
  await vi.waitFor(() => {
    if (!check()) throw new Error(describeState())
  }, { timeout: 3000, interval: 20 })
}

function button(root: ParentNode, text: string): HTMLButtonElement | undefined {
  return [...root.querySelectorAll('button')].find((item) => item.textContent?.trim() === text)
}

function ok(data: unknown) {
  return { code: 'OK', message: 'success', data, requestId: 'req_ok' }
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  mock.onGet(ADMIN_CATEGORIES_URL).reply(200, ok([CATEGORY]))
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  router = null
  document.body.innerHTML = ''
})

describe('admin course audit management', () => {
  it('uses management course details for audit decisions and offline submissions', async () => {
    mock.onPost(DECISION_URL).reply(200, ok(DETAIL))
    mock.onPost(`${COURSES_URL}/course-1/submit`).reply(200, ok(DETAIL))

    const decided: CourseDetailData = await decideCourseAudit(
      'course-1',
      { action: 'APPROVE', reason: '', version: 2 },
      'decision-key',
    )
    const submitted: CourseDetailData = await submitOfflineCourse('course-1', 2, 'submit-key')

    expect(decided.createdAt).toBe('2026-11-27T00:00:00Z')
    expect(submitted.updatedAt).toBe('2026-11-28T00:00:00Z')
    expect(JSON.parse(String(mock.history.post[0]?.data))).toEqual({
      action: 'APPROVE',
      reason: '',
      version: 2,
    })
    expect(JSON.parse(String(mock.history.post[1]?.data))).toEqual({ version: 2 })
    expect((mock.history.post[0]?.headers as Record<string, unknown>)['Idempotency-Key']).toBe('decision-key')
    expect((mock.history.post[1]?.headers as Record<string, unknown>)['Idempotency-Key']).toBe('submit-key')
  })

  it('requires rejection reason and confirmation, then sends current version and idempotency key', async () => {
    const rejected = { ...PREVIEW, status: 'REJECTED', rejectionReason: '补充视频', reviewedAt: '2026-11-28T00:01:00Z' }
    mock.onGet(AUDIT_URL).replyOnce(200, ok(PREVIEW))
    mock.onGet(AUDIT_URL).reply(200, ok(rejected))
    mock.onPost(DECISION_URL).reply(200, ok(rejected))
    const root = await mount(CourseAuditView, '/admin/courses/course-1/audit')
    await until(() => root.textContent?.includes('审核操作') === true, () => root.textContent ?? '')
    expect(root.textContent).not.toContain('学习辅助')
    button(root, '驳回课程')?.click()
    await nextTick()
    const dialog = root.querySelector('[role="dialog"]')!
    button(dialog, '确认驳回课程')?.click()
    await nextTick()
    expect(dialog.textContent).toContain('请确认本次高风险操作')
    expect(mock.history.post).toHaveLength(0)
    const textarea = dialog.querySelector('textarea')!
    textarea.value = '补充视频'
    textarea.dispatchEvent(new Event('input', { bubbles: true }))
    dialog.querySelector<HTMLElement>('input[type="checkbox"]')!.click()
    await nextTick()
    button(dialog, '确认驳回课程')?.click()
    await until(() => root.textContent?.includes('驳回课程已生效') === true, () => root.textContent ?? '')
    expect(JSON.parse(String(mock.history.post[0]?.data))).toEqual({ action: 'REJECT', reason: '补充视频', version: 2 })
    expect((mock.history.post[0]?.headers as Record<string, unknown>)['Idempotency-Key']).toEqual(expect.any(String))
  })

  it('shows structured readiness errors on 422 without retrying approval', async () => {
    mock.onGet(AUDIT_URL).reply(200, ok(PREVIEW))
    mock.onPost(DECISION_URL).reply(422, {
      code: 'COURSE_NOT_READY', message: 'not ready', requestId: 'req_422',
      errors: [{ field: 'chapters.chapter-1.videos.video-1', message: 'Enabled video processing failed' }],
    })
    const root = await mount(CourseAuditView, '/admin/courses/course-1/audit')
    await until(() => root.textContent?.includes('审核操作') === true, () => root.textContent ?? '')
    button(root, '审核通过')?.click()
    await nextTick()
    const dialog = root.querySelector('[role="dialog"]')!
    dialog.querySelector<HTMLElement>('input[type="checkbox"]')!.click()
    await nextTick()
    button(dialog, '确认审核通过')?.click()
    await until(() => root.textContent?.includes('chapters.chapter-1.videos.video-1') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('课程尚未满足发布条件')
    expect(mock.history.post).toHaveLength(1)
  })

  it('refreshes after version conflict and never automatically retries the write', async () => {
    mock.onGet(AUDIT_URL).replyOnce(200, ok(PREVIEW))
    mock.onGet(AUDIT_URL).reply(200, ok({ ...PREVIEW, version: 3 }))
    mock.onPost(DECISION_URL).reply(409, { code: 'VERSION_CONFLICT', message: 'conflict', requestId: 'req_409' })
    const root = await mount(CourseAuditView, '/admin/courses/course-1/audit')
    await until(() => root.textContent?.includes('审核操作') === true, () => root.textContent ?? '')
    button(root, '审核通过')?.click()
    await nextTick()
    const dialog = root.querySelector('[role="dialog"]')!
    dialog.querySelector<HTMLElement>('input[type="checkbox"]')!.click()
    await nextTick()
    button(dialog, '确认审核通过')?.click()
    await until(() => root.textContent?.includes('课程版本已变化') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('当前版本：3')
    expect(mock.history.post).toHaveLength(1)
  })

  it('only republishes an unchanged approved offline version and resubmits edited offline courses', async () => {
    const unchanged = {
      ...PREVIEW,
      status: 'OFFLINE',
      auditRecords: [
        { id: 'a-2', action: 'OFFLINE', operator: PREVIEW.lecturer, fromStatus: 'PUBLISHED', toStatus: 'OFFLINE', reason: null, courseVersion: 2, createdAt: '2026-11-28T00:02:00Z' },
        { id: 'a-1', action: 'APPROVE', operator: PREVIEW.lecturer, fromStatus: 'PENDING_REVIEW', toStatus: 'PUBLISHED', reason: null, courseVersion: 2, createdAt: '2026-11-28T00:01:00Z' },
      ],
    }
    mock.onGet(AUDIT_URL).replyOnce(200, ok(unchanged))
    mock.onGet(AUDIT_URL).reply(200, ok({ ...unchanged, status: 'PENDING_REVIEW', auditRecords: [] }))
    mock.onPatch(STATUS_URL).reply(200, ok({ ...unchanged, status: 'PUBLISHED' }))
    const root = await mount(CourseAuditView, '/admin/courses/course-1/audit')
    await until(() => root.textContent?.includes('审核操作') === true, () => root.textContent ?? '')
    expect(button(root, '重新上架')).toBeDefined()
    expect(button(root, '重新提交审核')).toBeUndefined()
    button(root, '重新上架')?.click()
    await nextTick()
    const dialog = root.querySelector('[role="dialog"]')!
    dialog.querySelector<HTMLElement>('input[type="checkbox"]')!.click()
    await nextTick()
    button(dialog, '确认重新上架')?.click()
    await until(() => mock.history.patch.length === 1, () => 'missing republish')
    expect(JSON.parse(String(mock.history.patch[0]?.data))).toEqual({ action: 'REPUBLISH', reason: '', version: 2 })
  })

  it('confirms offline from all courses and preserves learning history messaging', async () => {
    mock.onGet(COURSES_URL).replyOnce(200, ok({ items: [COURSE], total: 1, page: 1, pageSize: 20, totalPages: 1 }))
    mock.onGet(COURSES_URL).reply(200, ok({ items: [{ ...COURSE, status: 'OFFLINE' }], total: 1, page: 1, pageSize: 20, totalPages: 1 }))
    mock.onPatch(STATUS_URL).reply(200, ok({ ...PREVIEW, status: 'OFFLINE' }))
    const root = await mount(AllCoursesView)
    await until(() => root.textContent?.includes('审核课程') === true, () => root.textContent ?? '')
    button(root, '下架')?.click()
    await nextTick()
    const dialog = root.querySelector('[role="dialog"]')!
    expect(dialog.textContent).toContain('历史学习记录保留')
    button(dialog, '确认下架')?.click()
    await nextTick()
    expect(mock.history.patch).toHaveLength(0)
    dialog.querySelector<HTMLElement>('input[type="checkbox"]')!.click()
    await nextTick()
    button(dialog, '确认下架')?.click()
    await until(() => root.textContent?.includes('课程已下架') === true, () => root.textContent ?? '')
    expect(JSON.parse(String(mock.history.patch[0]?.data))).toEqual({ action: 'OFFLINE', reason: '', version: 2 })
  })

  it('creates categories and reloads after an edit version conflict', async () => {
    mock.onGet(ADMIN_CATEGORIES_URL).replyOnce(200, ok([CATEGORY]))
    mock.onGet(ADMIN_CATEGORIES_URL).reply(200, ok([{ ...CATEGORY, version: 4 }]))
    mock.onPost(ADMIN_CATEGORIES_URL).reply(200, ok({ ...CATEGORY, id: 'category-2', name: '新分类', version: 0 }))
    mock.onPatch('/admin/categories/category-1').reply(409, { code: 'VERSION_CONFLICT', message: 'conflict', requestId: 'req_cat' })
    const root = await mount(CategoriesView)
    await until(() => root.textContent?.includes('技术') === true, () => root.textContent ?? '')
    button(root, '新增分类')?.click()
    await nextTick()
    let dialog = document.querySelector('[role="dialog"]')!
    const inputs = dialog.querySelectorAll('input')
    ;(inputs[0] as HTMLInputElement).value = '新分类'
    inputs[0].dispatchEvent(new Event('input', { bubbles: true }))
    button(dialog, '保存')?.click()
    await until(() => mock.history.post.length === 1, () => 'missing category create')
    expect(JSON.parse(String(mock.history.post[0]?.data))).toMatchObject({ name: '新分类', enabled: true })
    await until(() => root.textContent?.includes('分类已新增') === true, () => root.textContent ?? '')
    button(root, '编辑')?.click()
    await nextTick()
    dialog = document.querySelector('[role="dialog"]')!
    const nameInput = dialog.querySelector('input')!
    nameInput.value = '修订分类'
    nameInput.dispatchEvent(new Event('input', { bubbles: true }))
    button(dialog, '保存')?.click()
    await until(() => root.textContent?.includes('分类版本已变化') === true, () => root.textContent ?? '')
    expect(mock.history.patch).toHaveLength(1)
    expect(root.textContent).toContain('版本')
  })
})
