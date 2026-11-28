import type { AxiosRequestConfig } from 'axios'
import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createPinia, setActivePinia } from 'pinia'
import { createApp, h, nextTick, type Component, type VNode } from 'vue'
import { createMemoryHistory } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { clearAuthMemory } from '@/api/auth/auth'
import { apiClient, clearCsrfToken } from '@/api/client'
import { createCourse, listCourses } from '@/api/management/courses'
import type {
  CategoryData,
  CourseDetailData,
  ManagementCourseItem,
} from '@/api/management/types'
import CourseEditView from '@/pages/lecturer/CourseEditView.vue'
import CoursesView from '@/pages/lecturer/CoursesView.vue'
import DashboardView from '@/pages/lecturer/DashboardView.vue'
import { createAppRouter } from '@/router'
import { useUserStore } from '@/stores/user'
import type { UserSummary } from '@/stores/user'

const mock = new MockAdapter(apiClient)
const DASHBOARD_URL = '/management/dashboard'
const COURSES_URL = '/management/courses'
const CATEGORIES_URL = '/categories'
const COURSE_ID = '10000000-0000-4000-8000-000000000001'
const LECTURER_ID = '10000000-0000-4000-8000-000000000002'

const CATEGORY: CategoryData = {
  id: '20000000-0000-4000-8000-000000000001',
  name: '技术基础',
  enabled: true,
  sortOrder: 10,
  courseCount: 2,
  version: 0,
  createdAt: '2026-11-01T00:00:00Z',
}

const COURSE_ITEM: ManagementCourseItem = {
  courseId: COURSE_ID,
  courseTitle: '示例课程',
  status: 'DRAFT',
  sensitivity: 'NORMAL',
  category: { id: CATEGORY.id, name: CATEGORY.name, enabled: true },
  lecturer: { id: LECTURER_ID, displayName: '示例讲师' },
  cover: { status: 'PENDING', url: '/api/v1/files/course-covers/placeholder' },
  validVideoCount: 2,
  completedVideoRecordCount: 3,
  learnerCount: 4,
  submittedAt: null,
  reviewedAt: null,
  rejectionReason: null,
  version: 0,
  updatedAt: '2026-11-27T00:00:00Z',
  capabilities: {
    canEdit: true,
    canSubmit: false,
    canPreview: true,
    canViewStats: true,
    canManageQuiz: false,
  },
}

const DETAIL: CourseDetailData = {
  id: COURSE_ID,
  title: '示例课程',
  categoryId: CATEGORY.id,
  category: COURSE_ITEM.category,
  summary: '课程简介',
  sensitivity: 'NORMAL',
  lecturer: COURSE_ITEM.lecturer,
  status: 'DRAFT',
  version: 2,
  rejectionReason: null,
  cover: COURSE_ITEM.cover,
  chapters: [],
  videos: [],
  learningAssist: { status: 'PENDING' },
  quiz: null,
  capabilities: COURSE_ITEM.capabilities,
  submittedAt: null,
  reviewedAt: null,
  createdAt: '2026-11-01T00:00:00Z',
  updatedAt: '2026-11-27T00:00:00Z',
}

function envelope<T>(data: T) {
  return { code: 'OK', message: 'success', data, requestId: 'req_test_lecturer_course' }
}

function failure(code: string, message = '请求失败') {
  return { code, message, data: null, requestId: 'req_test_lecturer_course_fail' }
}

function summary(permissions: string[]): UserSummary {
  return {
    id: LECTURER_ID,
    username: 'lecturer',
    displayName: '示例讲师',
    roles: [{ code: 'lecturer', name: '讲师' }],
    permissions,
    mustChangePassword: false,
    version: 1,
    homePath: '/lecturer/dashboard',
    status: 'ENABLED',
  }
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null
let router: ReturnType<typeof createAppRouter> | null = null

async function openPage(
  component: Component,
  initial: string,
  permissions = ['profile:self', 'course:create', 'course:manage:own', 'course:learn'],
): Promise<HTMLElement> {
  host = document.createElement('div')
  document.body.appendChild(host)
  const pinia = createPinia()
  setActivePinia(pinia)
  const userStore = useUserStore()
  userStore.setSession({ user: summary(permissions), csrfToken: 'session-token' })
  router = createAppRouter(createMemoryHistory())
  app = createApp({ render: (): VNode => h(component) })
  app.use(pinia)
  app.use(router)
  app.use(ElementPlus)
  await router.push(initial)
  await router.isReady()
  app.mount(host)
  return host
}

function input(id: string): HTMLInputElement | null {
  return host?.querySelector<HTMLInputElement>(`#${id}`) ?? null
}

function inputByName(name: string): HTMLInputElement | null {
  return host?.querySelector<HTMLInputElement>(`input[name="${name}"]`) ?? null
}

async function fill(id: string, value: string): Promise<void> {
  const field = input(id)
  if (!field) throw new Error(`missing input #${id}`)
  field.value = value
  field.dispatchEvent(new Event('input', { bubbles: true }))
  await nextTick()
}

async function fillByName(name: string, value: string): Promise<void> {
  const field = inputByName(name)
  if (!field) throw new Error(`missing input ${name}`)
  field.value = value
  field.dispatchEvent(new Event('input', { bubbles: true }))
  await nextTick()
}

function submitFirstForm(): void {
  const form = host?.querySelector('form')
  if (!form) throw new Error('missing form')
  form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
}

function clickButton(text: string): void {
  const button = [...(host?.querySelectorAll('button') ?? [])].find(
    (node) => node.textContent?.trim() === text,
  )
  if (!button) throw new Error(`missing button ${text}`)
  button.click()
}

function statusText(): string {
  return host?.querySelector('[role="status"][aria-live="polite"]')?.textContent ?? ''
}

async function until(check: () => boolean, describeState: () => string): Promise<void> {
  await vi.waitFor(
    () => {
      if (!check()) throw new Error(describeState())
    },
    { timeout: 3_000, interval: 20 },
  )
}

const waitStatus = (fragment: string) =>
  until(() => statusText().includes(fragment), () => `status: ${statusText()}`)

function headerOf(config: AxiosRequestConfig | undefined, name: string): string | undefined {
  const headers = config?.headers as Record<string, unknown> | undefined
  const value = headers?.[name] ?? headers?.[name.toLowerCase()]
  return typeof value === 'string' ? value : undefined
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  clearAuthMemory()
  clearCsrfToken()
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  router = null
  document.body.innerHTML = ''
})

describe('management course API', () => {
  it('serializes whitelisted filters and pagination', async () => {
    mock.onGet(COURSES_URL).reply(200, envelope({ items: [], total: 0, page: 2, pageSize: 20, totalPages: 0 }))
    await listCourses({ keyword: '课程', status: 'DRAFT', page: 2, pageSize: 20 })

    const request = mock.history.get.find((entry) => entry.url === COURSES_URL)
    expect(Object.fromEntries(request?.params ?? [])).toMatchObject({ keyword: '课程', status: 'DRAFT', page: '2', pageSize: '20' })
  })

  it('sends the create idempotency key and returns course detail', async () => {
    mock.onPost(COURSES_URL).reply(201, envelope(DETAIL))
    const result = await createCourse(
      { title: '示例课程', categoryId: CATEGORY.id, summary: '课程简介', sensitivity: 'NORMAL' },
      'course-key',
    )

    const request = mock.history.post.find((entry) => entry.url === COURSES_URL)
    expect(headerOf(request, 'Idempotency-Key')).toBe('course-key')
    expect(result.id).toBe(COURSE_ID)
  })
})

describe('lecturer course pages', () => {
  it('renders dashboard counts and recent courses without percentage fields', async () => {
    mock.onGet(DASHBOARD_URL).reply(200, envelope({
      summary: {
        courseCount: 6,
        draftCount: 1,
        pendingReviewCount: 1,
        publishedCount: 1,
        rejectedCount: 1,
        pendingReplyCount: 2,
      },
      recentCourses: [COURSE_ITEM],
    }))
    const root = await openPage(DashboardView, '/lecturer/dashboard')
    await waitStatus('教学工作台已加载')

    expect(root.textContent).toContain('课程总数')
    expect(root.textContent).toContain('待回复评价')
    expect(root.textContent).toContain('示例课程')
    expect(root.textContent).not.toMatch(/progressPercent|completionRate|完成百分比/)
  })

  it('shows read-only courses without an edit action', async () => {
    const readOnly = {
      ...COURSE_ITEM,
      status: 'PUBLISHED' as const,
      capabilities: { ...COURSE_ITEM.capabilities, canEdit: false },
    }
    mock.onGet(CATEGORIES_URL).reply(200, envelope([CATEGORY]))
    mock.onGet(COURSES_URL).reply(200, envelope({ items: [readOnly], total: 1, page: 1, pageSize: 20, totalPages: 1 }))
    const root = await openPage(CoursesView, '/lecturer/courses')
    await waitStatus('共 1 门课程')

    expect(root.textContent).toContain('只读')
    expect(root.textContent).toContain('预览')
    expect([...root.querySelectorAll('button')].some((button) => button.textContent?.trim() === '编辑')).toBe(false)
  })

  it('applies keyword filters and resets pagination', async () => {
    mock.onGet(CATEGORIES_URL).reply(200, envelope([CATEGORY]))
    mock.onGet(COURSES_URL).reply(200, envelope({ items: [], total: 0, page: 1, pageSize: 20, totalPages: 0 }))
    await openPage(CoursesView, '/lecturer/courses')
    await waitStatus('共 0 门课程')

    await fillByName('keyword', '筛选课程')
    submitFirstForm()
    await until(() => mock.history.get.filter((entry) => entry.url === COURSES_URL).length === 2, () => 'course list not reloaded')

    const request = mock.history.get.filter((entry) => entry.url === COURSES_URL)[1]
    expect(Object.fromEntries(request?.params ?? [])).toMatchObject({ keyword: '筛选课程', page: '1' })
  })

  it('creates a draft with an idempotency key and opens the edit route', async () => {
    mock.onGet(CATEGORIES_URL).reply(200, envelope([CATEGORY]))
    mock.onPost(COURSES_URL).reply(201, envelope({ ...DETAIL, id: COURSE_ID, version: 0 }))
    mock.onGet(`${COURSES_URL}/${COURSE_ID}`).reply(200, envelope(DETAIL))
    await openPage(CourseEditView, '/lecturer/courses/new')
    await waitStatus('请填写课程基本信息')

    await fill('course-title', '新课程')
    await fill('course-summary', '新课程简介')
    await new Promise((resolve) => setTimeout(resolve, 80))
    submitFirstForm()
    await until(
      () => router?.currentRoute.value.path === `/lecturer/courses/${COURSE_ID}/edit`,
      () => `route=${router?.currentRoute.value.fullPath}; status=${statusText()}; posts=${mock.history.post.length}; body=${host?.textContent ?? ''}`,
    )

    const request = mock.history.post.find((entry) => entry.url === COURSES_URL)
    expect(headerOf(request, 'Idempotency-Key')).toBeTruthy()
    expect(JSON.parse(String(request?.data))).toEqual({
      title: '新课程',
      categoryId: CATEGORY.id,
      summary: '新课程简介',
      sensitivity: 'NORMAL',
    })
  })

  it('shows quiz settings for managers even when published course content is read-only', async () => {
    const managed = {
      ...DETAIL,
      status: 'PUBLISHED' as const,
      capabilities: { ...DETAIL.capabilities, canEdit: false, canManageQuiz: true },
    }
    mock.onGet(CATEGORIES_URL).reply(200, envelope([CATEGORY]))
    mock.onGet(`${COURSES_URL}/${COURSE_ID}`).reply(200, envelope(managed))
    mock.onGet(`${COURSES_URL}/${COURSE_ID}/quiz`).reply(200, envelope({
      id: 'quiz-1', courseId: COURSE_ID, enabled: false, title: '课程测验', description: null,
      version: 0, questionCount: 0, totalScore: 0, questions: [],
    }))
    const root = await openPage(CourseEditView, `/lecturer/courses/${COURSE_ID}/edit`)
    await waitStatus('课程资料已加载')
    expect(root.textContent).toContain('测验设置')
    const tab = [...root.querySelectorAll<HTMLElement>('[role="tab"]')].find((node) => node.textContent?.includes('测验设置'))
    expect(tab).toBeDefined()
    tab?.click()
    await until(() => root.textContent?.includes('测验配置独立于课程审核') === true, () => root.textContent ?? '')
    expect(mock.history.get.some((entry) => entry.url === `${COURSES_URL}/${COURSE_ID}/quiz`)).toBe(true)
  })

  it('keeps the edit draft on version conflict and submits the reloaded version', async () => {
    const latest = { ...DETAIL, title: '服务器最新', version: 3 }
    mock.onGet(CATEGORIES_URL).reply(200, envelope([CATEGORY]))
    mock
      .onGet(`${COURSES_URL}/${COURSE_ID}`)
      .replyOnce(200, envelope(DETAIL))
      .onGet(`${COURSES_URL}/${COURSE_ID}`)
      .reply(200, envelope(latest))
    mock
      .onPatch(`${COURSES_URL}/${COURSE_ID}`)
      .replyOnce(409, failure('VERSION_CONFLICT', '版本冲突'))
      .onPatch(`${COURSES_URL}/${COURSE_ID}`)
      .reply(200, envelope({ ...latest, title: '我的草稿', version: 4 }))
    const root = await openPage(CourseEditView, `/lecturer/courses/${COURSE_ID}/edit`)
    await waitStatus('课程资料已加载')
    expect(root.textContent).not.toContain('测验设置')
    expect(mock.history.get.some((entry) => entry.url === `${COURSES_URL}/${COURSE_ID}/quiz`)).toBe(false)

    await fill('course-title', '我的草稿')
    submitFirstForm()
    await waitStatus('课程版本已变化')
    expect(input('course-title')?.value).toBe('我的草稿')

    clickButton('重新加载最新课程')
    await waitStatus('已加载最新课程版本')
    expect(input('course-title')?.value).toBe('我的草稿')

    submitFirstForm()
    await waitStatus('课程基本信息已保存')
    const requests = mock.history.patch.filter((entry) => entry.url === `${COURSES_URL}/${COURSE_ID}`)
    expect(JSON.parse(String(requests[1]?.data))).toMatchObject({ title: '我的草稿', version: 3 })
  })

  it('renders locked course details without an editable form', async () => {
    mock.onGet(CATEGORIES_URL).reply(200, envelope([CATEGORY]))
    mock.onGet(`${COURSES_URL}/${COURSE_ID}`).reply(200, envelope({
      ...DETAIL,
      status: 'PUBLISHED',
      capabilities: { ...DETAIL.capabilities, canEdit: false },
    }))
    const root = await openPage(CourseEditView, `/lecturer/courses/${COURSE_ID}/edit`)
    await waitStatus('课程资料已加载')

    expect(root.textContent).toContain('课程当前为只读状态')
    expect(input('course-title')).toBeNull()
  })

  it('requires a lecturer assignment for administrator-created courses', async () => {
    mock.onGet(CATEGORIES_URL).reply(200, envelope([CATEGORY]))
    await openPage(
      CourseEditView,
      '/lecturer/courses/new',
      ['profile:self', 'course:create', 'course:manage:all'],
    )
    await waitStatus('请填写课程基本信息')

    expect(input('course-lecturer-id')).not.toBeNull()
    await fill('course-title', '管理员代建')
    await fill('course-summary', '课程简介')
    submitFirstForm()
    await until(() => host?.textContent?.includes('管理员创建或改派课程时必须指定讲师。') === true, () => host?.textContent ?? '')
    expect(mock.history.post).toHaveLength(0)
  })
})

describe('lecturer submit for review (D-045 High-1)', () => {
  it('submits a draft with the current version and a reused idempotency key', async () => {
    const draft = { ...DETAIL, capabilities: { ...DETAIL.capabilities, canSubmit: true } }
    const submitted = {
      ...draft,
      status: 'PENDING_REVIEW',
      version: 3,
      capabilities: { ...draft.capabilities, canSubmit: false, canEdit: false },
    }
    mock.onGet(CATEGORIES_URL).reply(200, envelope([CATEGORY]))
    mock.onGet(`${COURSES_URL}/${COURSE_ID}`).reply(200, envelope(draft))
    mock.onPost(`${COURSES_URL}/${COURSE_ID}/submit`).replyOnce(500, failure('NETWORK_ERROR'))
    mock.onPost(`${COURSES_URL}/${COURSE_ID}/submit`).replyOnce(200, envelope(submitted))
    await openPage(CourseEditView, `/lecturer/courses/${COURSE_ID}/edit`)
    await until(
      () => host?.textContent?.includes('提交审核') === true,
      () => `submit entry missing; body=${host?.textContent ?? ''}`,
    )

    clickButton('提交审核')
    await until(() => mock.history.post.length === 1, () => 'first submit not sent')
    const firstBody = JSON.parse(String(mock.history.post[0]?.data))
    expect(firstBody).toEqual({ version: 2 })
    const firstKey = headerOf(mock.history.post[0], 'Idempotency-Key')

    // 相同输入的失败重试必须复用同一幂等键（页面规划 §6.7 第 778 条）。
    clickButton('提交审核')
    await until(
      () => host?.textContent?.includes('课程已提交审核') === true,
      () => `status=${statusText()}; posts=${mock.history.post.length}; body=${host?.textContent ?? ''}`,
    )
    expect(mock.history.post).toHaveLength(2)
    expect(headerOf(mock.history.post[1], 'Idempotency-Key')).toBe(firstKey)
    expect(JSON.parse(String(mock.history.post[1]?.data))).toEqual({ version: 2 })
    expect(statusText()).toContain('内容锁定')
  })

  it('regenerates the idempotency key after a version conflict and keeps the draft', async () => {
    const draft = { ...DETAIL, capabilities: { ...DETAIL.capabilities, canSubmit: true } }
    mock.onGet(CATEGORIES_URL).reply(200, envelope([CATEGORY]))
    mock.onGet(`${COURSES_URL}/${COURSE_ID}`).reply(200, envelope(draft))
    mock.onPost(`${COURSES_URL}/${COURSE_ID}/submit`).replyOnce(
      409,
      failure('VERSION_CONFLICT', 'course modified'),
    )
    await openPage(CourseEditView, `/lecturer/courses/${COURSE_ID}/edit`)
    await until(
      () => host?.textContent?.includes('提交审核') === true,
      () => 'submit entry missing',
    )
    clickButton('提交审核')
    await until(
      () => host?.textContent?.includes('课程版本已变化') === true,
      () => `conflict hint missing; status=${statusText()}`,
    )
    expect(mock.history.post).toHaveLength(1)
    expect(headerOf(mock.history.post[0], 'Idempotency-Key')).toEqual(expect.any(String))
  })
})
