import type { AxiosRequestConfig } from 'axios'
import MockAdapter from 'axios-mock-adapter'
import ElementPlus from 'element-plus'
import { createPinia, setActivePinia } from 'pinia'
import { createApp, h, nextTick, type Component, type VNode } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from '@/api/client'
import QuizAttemptView from '@/pages/quizzes/QuizAttemptView.vue'
import QuizCenterView from '@/pages/quizzes/QuizCenterView.vue'
import { useUserStore } from '@/stores/user'

const mock = new MockAdapter(apiClient)
const localStorageSetItem = vi.fn()
const sessionStorageSetItem = vi.fn()
const COURSE_ID = 'course-1'
const ATTEMPT_ID = 'attempt-1'
const AVAILABLE_URL = '/quizzes/available'
const DESCRIPTION_URL = `/courses/${COURSE_ID}/quiz`
const START_URL = `/courses/${COURSE_ID}/quiz/attempts`
const ANSWERS_URL = `/quiz-attempts/${ATTEMPT_ID}/answers`
const SUBMIT_URL = `/quiz-attempts/${ATTEMPT_ID}/submit`
const RESULT_URL = `/quiz-attempts/${ATTEMPT_ID}`

const DESCRIPTION = {
  title: '课程测验',
  description: '完成测验，检验学习成果。',
  questionCount: 2,
  totalScore: 20,
  optional: true,
  allowRetake: true,
  questionTypes: [
    { type: 'SINGLE_CHOICE', instruction: '选择一个选项' },
    { type: 'MULTIPLE_CHOICE', instruction: '选择一个或多个选项' },
  ],
  latestAttempt: null,
}

const ATTEMPT = {
  attemptId: ATTEMPT_ID,
  status: 'IN_PROGRESS',
  version: 0,
  startedAt: '2026-11-28T00:00:00Z',
  quiz: { title: DESCRIPTION.title, description: DESCRIPTION.description, questionCount: 2, totalScore: 20 },
  questions: [
    {
      id: 'question-1', type: 'SINGLE_CHOICE', stem: '<img src=x onerror="window.attacked=1">', score: 10, sortOrder: 1,
      options: [{ id: 'option-a', text: '选项 A' }, { id: 'option-b', text: '选项 B' }],
    },
    {
      id: 'question-2', type: 'MULTIPLE_CHOICE', stem: '多选题', score: 10, sortOrder: 2,
      options: [{ id: 'option-c', text: '选项 C' }, { id: 'option-d', text: '选项 D' }],
    },
  ],
  answers: [
    { questionId: 'question-1', optionIds: [] },
    { questionId: 'question-2', optionIds: [] },
  ],
  answeredCount: 0,
}

const RESULT = {
  attemptId: ATTEMPT_ID,
  status: 'SUBMITTED',
  score: 15,
  totalScore: 20,
  submittedAt: '2026-11-28T00:10:00Z',
  questionResults: [
    {
      questionId: 'question-1', type: 'SINGLE_CHOICE', stem: ATTEMPT.questions[0].stem,
      score: 10, totalScore: 10, selectedOptions: [{ optionId: 'option-b', text: '选项 B' }],
    },
    {
      questionId: 'question-2', type: 'MULTIPLE_CHOICE', stem: '多选题',
      score: 5, totalScore: 10, selectedOptions: [{ optionId: 'option-c', text: '选项 C' }],
    },
  ],
}

const AVAILABLE_ITEM = {
  course: { id: COURSE_ID, title: '课程' },
  quiz: { title: '课程测验', questionCount: 2, totalScore: 20 },
  answered: false,
  latestAttempt: null,
  action: 'START',
}

function ok(data: unknown) {
  return { code: 'OK', message: 'success', data, requestId: 'req_quiz_learner' }
}

function failure(code: string, message = '请求失败') {
  return { code, message, data: null, requestId: 'req_quiz_learner_error' }
}

function listData(items: unknown[] = [AVAILABLE_ITEM], total = items.length) {
  return { items, total, page: 1, pageSize: 20, totalPages: Math.max(1, Math.ceil(total / 20)) }
}

function headerOf(config: AxiosRequestConfig | undefined, name: string): string | undefined {
  const headers = config?.headers as Record<string, unknown> | undefined
  const value = headers?.[name] ?? headers?.[name.toLowerCase()]
  return typeof value === 'string' ? value : undefined
}

let host: HTMLElement | null = null
let app: ReturnType<typeof createApp> | null = null
let router: ReturnType<typeof createRouter> | null = null

async function mount(component: Component, path: string): Promise<HTMLElement> {
  host = document.createElement('div')
  document.body.appendChild(host)
  const pinia = createPinia()
  setActivePinia(pinia)
  useUserStore().setSession({
    user: {
      id: 'learner-1', username: 'employee', displayName: '学员',
      roles: [{ code: 'employee', name: '员工' }], permissions: ['quiz:take', 'course:learn'],
      mustChangePassword: false, version: 1, homePath: '/employee/dashboard', status: 'ENABLED',
    },
    csrfToken: 'csrf-token',
  })
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { render: () => h('div') } },
      { path: '/quizzes', component: { render: () => h('div') } },
      { path: '/quizzes/attempts/new', component: { render: () => h('div') } },
      { path: '/quizzes/attempts/:attemptId', component: { render: () => h('div') } },
      { path: '/courses/:courseId', component: { render: () => h('div') } },
    ],
  })
  await router.push(path)
  await router.isReady()
  app = createApp({ render: (): VNode => h(component) })
  app.use(pinia)
  app.use(router)
  app.use(ElementPlus)
  app.mount(host)
  return host
}

async function until(check: () => boolean, describeState: () => string): Promise<void> {
  await vi.waitFor(() => {
    if (!check()) throw new Error(describeState())
  }, { timeout: 4000, interval: 20 })
}

function button(text: string): HTMLButtonElement {
  const node = [...(host?.querySelectorAll('button') ?? [])].find((item) => item.textContent?.trim() === text)
  if (!node) throw new Error(`missing button ${text}; text=${host?.textContent ?? ''}`)
  return node
}

async function choose(questionId: string, optionId: string): Promise<void> {
  const input = host?.querySelector<HTMLInputElement>(`input[name="question-${questionId}"][value="${optionId}"]`)
  if (!input) throw new Error(`missing option ${optionId}`)
  input.checked = true
  input.dispatchEvent(new Event('change', { bubbles: true }))
  await nextTick()
}

async function startFromDescription(): Promise<void> {
  mock.onGet(DESCRIPTION_URL).reply(200, ok(DESCRIPTION))
  mock.onPost(START_URL).reply(200, ok(ATTEMPT))
  const root = await mount(QuizAttemptView, `/quizzes/attempts/new?courseId=${COURSE_ID}`)
  await until(() => root.textContent?.includes('开始或恢复作答') === true, () => root.textContent ?? '')
  button('开始或恢复作答').click()
  await until(() => root.querySelectorAll('input[type="radio"], input[type="checkbox"]').length === 4, () => root.textContent ?? '')
  return root
}

beforeEach(() => {
  mock.reset()
  mock.resetHistory()
  localStorageSetItem.mockClear()
  sessionStorageSetItem.mockClear()
  const storage = (setItem: (key: string, value: string) => void) => ({
    length: 0,
    getItem: () => null,
    setItem,
    removeItem: () => undefined,
    clear: () => undefined,
  })
  vi.stubGlobal('localStorage', storage(localStorageSetItem))
  vi.stubGlobal('sessionStorage', storage(sessionStorageSetItem))
})

afterEach(() => {
  app?.unmount()
  host?.remove()
  app = null
  host = null
  router = null
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  document.body.innerHTML = ''
})

describe('quiz center', () => {
  it('loads the course deep link, filters and paginates without percentage fields', async () => {
    mock.onGet(AVAILABLE_URL).reply(200, ok(listData([AVAILABLE_ITEM], 21)))
    const root = await mount(QuizCenterView, `/quizzes?courseId=${COURSE_ID}`)
    await until(() => root.textContent?.includes('课程测验') === true, () => root.textContent ?? '')
    expect(root.querySelectorAll('.page-heading')).toHaveLength(1)
    expect(root.querySelector('.filter-panel.surface-panel')).not.toBeNull()
    expect(root.querySelector('.table-pagination')).not.toBeNull()
    expect(Object.fromEntries(mock.history.get[0]?.params ?? [])).toMatchObject({ courseId: COURSE_ID, page: '1', pageSize: '20' })
    expect(root.textContent).toContain('开始测验')
    expect(root.textContent?.toLowerCase()).not.toMatch(/progresspercent|completionrate|完成百分比/)

    const keyword = root.querySelector<HTMLInputElement>('input[name="keyword"]')!
    keyword.value = '筛选'
    keyword.dispatchEvent(new Event('input', { bubbles: true }))
    await nextTick()
    root.querySelector('form')?.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }))
    await until(() => mock.history.get.length === 2, () => 'missing filtered request')
    expect(Object.fromEntries(mock.history.get[1]?.params ?? [])).toMatchObject({ keyword: '筛选', page: '1' })

    root.querySelector<HTMLButtonElement>('.el-pagination .btn-next')?.click()
    await until(() => mock.history.get.length === 3, () => 'missing page request')
    expect(Object.fromEntries(mock.history.get[2]?.params ?? [])).toMatchObject({ page: '2' })
  })

  it('opens results, retakes and new attempts with a courseId query', async () => {
    mock.onGet(AVAILABLE_URL).reply(200, ok(listData([
      { ...AVAILABLE_ITEM, action: 'VIEW_RESULT', answered: true, latestAttempt: { id: ATTEMPT_ID, score: 15, totalScore: 20, submittedAt: '2026-11-28T00:10:00Z' } },
      { ...AVAILABLE_ITEM, course: { id: 'course-2', title: '课程二' }, action: 'RETAKE', answered: true, latestAttempt: { id: 'attempt-2', score: 10, totalScore: 20, submittedAt: '2026-11-28T00:10:00Z' } },
      { ...AVAILABLE_ITEM, course: { id: 'course-3', title: '课程三' } },
    ])))
    const root = await mount(QuizCenterView, '/quizzes')
    await until(() => root.textContent?.includes('课程三') === true, () => root.textContent ?? '')
    button('查看结果').click()
    await until(() => router?.currentRoute.value.params.attemptId === ATTEMPT_ID, () => router?.currentRoute.value.fullPath ?? '')
    expect(router?.currentRoute.value.query.courseId).toBe(COURSE_ID)

    button('重新作答').click()
    await until(() => router?.currentRoute.value.path === '/quizzes/attempts/new', () => router?.currentRoute.value.fullPath ?? '')
    expect(router?.currentRoute.value.query.courseId).toBe('course-2')

    button('开始测验').click()
    await until(() => router?.currentRoute.value.query.courseId === 'course-3', () => router?.currentRoute.value.query.courseId ?? '')
  })

  it('renders empty, failure and retry states and treats course text as plain text', async () => {
    mock.onGet(AVAILABLE_URL).networkErrorOnce()
    mock.onGet(AVAILABLE_URL).reply(200, ok(listData([])))
    const root = await mount(QuizCenterView, '/quizzes')
    await until(() => root.textContent?.includes('测验中心加载失败') === true, () => root.textContent ?? '')
    button('重新加载').click()
    await until(() => root.textContent?.includes('暂无符合条件的选做测验') === true, () => root.textContent ?? '')

    mock.resetHandlers()
    const payload = '<img src=x onerror="window.attacked=1">'
    mock.onGet(AVAILABLE_URL).reply(200, ok(listData([{ ...AVAILABLE_ITEM, course: { id: COURSE_ID, title: payload } }])))
    button('刷新').click()
    await until(() => root.textContent?.includes(payload) === true, () => root.textContent ?? '')
    expect(root.querySelector('.el-table img')).toBeNull()
    expect(root.innerHTML).toContain('&lt;img')
  })
})

describe('quiz attempt and result', () => {
  it('keeps one in-memory idempotency key across a network retry and generates a new key after refresh', async () => {
    mock.onGet(DESCRIPTION_URL).reply(200, ok(DESCRIPTION))
    mock.onPost(START_URL).networkErrorOnce()
    mock.onPost(START_URL).reply(200, ok(ATTEMPT))
    const root = await mount(QuizAttemptView, `/quizzes/attempts/new?courseId=${COURSE_ID}`)
    await until(() => root.textContent?.includes('开始或恢复作答') === true, () => root.textContent ?? '')
    button('开始或恢复作答').click()
    await until(() => root.textContent?.includes('开始或恢复作答失败') === true, () => root.textContent ?? '')
    button('开始或恢复作答').click()
    await until(() => root.querySelectorAll('input[type="radio"]').length === 2, () => root.textContent ?? '')
    expect(mock.history.post).toHaveLength(2)
    expect(headerOf(mock.history.post[0], 'Idempotency-Key')).toBe(headerOf(mock.history.post[1], 'Idempotency-Key'))
    expect(localStorageSetItem).not.toHaveBeenCalled()
    expect(sessionStorageSetItem).not.toHaveBeenCalled()

    const firstKey = headerOf(mock.history.post[0], 'Idempotency-Key')
    app?.unmount()
    host?.remove()
    mock.resetHistory()
    const refreshed = await mount(QuizAttemptView, `/quizzes/attempts/new?courseId=${COURSE_ID}`)
    await until(() => refreshed.textContent?.includes('开始或恢复作答') === true, () => refreshed.textContent ?? '')
    expect(mock.history.post).toHaveLength(0)
    button('开始或恢复作答').click()
    await until(() => mock.history.post.length === 1, () => 'refresh did not create on explicit start')
    expect(headerOf(mock.history.post[0], 'Idempotency-Key')).not.toBe(firstKey)
  })

  it('saves a complete snapshot, blocks duplicate submit and renders pure-text results', async () => {
    mock.onGet(DESCRIPTION_URL).reply(200, ok(DESCRIPTION))
    mock.onPost(START_URL).reply(200, ok(ATTEMPT))
    mock.onPut(ANSWERS_URL).reply((config) => {
      const payload = JSON.parse(String(config.data)) as { answers: Array<{ questionId: string; optionIds: string[] }> }
      return [200, ok({ ...ATTEMPT, version: 1, answers: payload.answers, answeredCount: 2 })]
    })
    mock.onPost(SUBMIT_URL).reply(200, ok(RESULT))
    const root = await startFromDescription()
    await choose('question-1', 'option-b')
    await choose('question-2', 'option-c')
    await choose('question-2', 'option-d')
    button('保存答案').click()
    await until(() => root.textContent?.includes('答案已保存') === true, () => root.textContent ?? '')
    expect(JSON.parse(String(mock.history.put[0]?.data))).toEqual({
      version: 0,
      answers: [
        { questionId: 'question-1', optionIds: ['option-b'] },
        { questionId: 'question-2', optionIds: ['option-c', 'option-d'] },
      ],
    })

    const submit = button('交卷')
    submit.click()
    submit.click()
    await until(() => root.textContent?.includes('测验结果') === true, () => root.textContent ?? '')
    expect(mock.history.post.filter((request) => request.url === SUBMIT_URL)).toHaveLength(1)
    expect(JSON.parse(String(mock.history.post.find((request) => request.url === SUBMIT_URL)?.data))).toEqual({ version: 1 })
    expect(headerOf(mock.history.post.find((request) => request.url === SUBMIT_URL), 'Idempotency-Key')).toBeTruthy()
    expect(root.textContent).toContain('15')
    expect(root.textContent).toContain('选项 B')
    expect(root.textContent).not.toMatch(/正确答案|答案解析|correctOptionIds/)
    expect(root.querySelector('.question-result img')).toBeNull()
    expect(root.textContent?.toLowerCase()).not.toContain('progresspercent')
  })

  it('warns about unanswered questions, saves before submit and allows cancellation', async () => {
    const order: string[] = []
    mock.onGet(DESCRIPTION_URL).reply(200, ok(DESCRIPTION))
    mock.onPost(START_URL).reply(200, ok(ATTEMPT))
    mock.onPut(ANSWERS_URL).reply((config) => {
      order.push('save')
      const payload = JSON.parse(String(config.data)) as { answers: Array<{ questionId: string; optionIds: string[] }> }
      return [200, ok({ ...ATTEMPT, version: 1, answers: payload.answers, answeredCount: 1 })]
    })
    mock.onPost(SUBMIT_URL).reply(() => {
      order.push('submit')
      return [200, ok(RESULT)]
    })
    const root = await startFromDescription()
    button('交卷').click()
    await nextTick()
    expect(root.querySelector('[role="alertdialog"]')?.textContent).toContain('还有 2 道题未作答')
    expect(mock.history.post.some((request) => request.url === SUBMIT_URL)).toBe(false)
    button('继续答题').click()
    await nextTick()
    expect(root.querySelector('[role="alertdialog"]')).toBeNull()

    await choose('question-1', 'option-b')
    button('交卷').click()
    await nextTick()
    expect(root.querySelector('[role="alertdialog"]')?.textContent).toContain('还有 1 道题未作答')
    button('确认交卷').click()
    await until(() => root.textContent?.includes('测验结果') === true, () => root.textContent ?? '')
    expect(mock.history.put).toHaveLength(1)
    expect(JSON.parse(String(mock.history.put[0]?.data)).answers[1].optionIds).toEqual([])
    expect(mock.history.put[0]?.url).toBe(ANSWERS_URL)
    expect(order).toEqual(['save', 'submit'])
  })

  it('preserves the local draft on version conflict and reloads without overwriting it', async () => {
    mock.onGet(DESCRIPTION_URL).reply(200, ok(DESCRIPTION))
    mock.onPost(START_URL).reply(200, ok(ATTEMPT))
    mock.onPut(ANSWERS_URL).replyOnce(409, failure('VERSION_CONFLICT'))
    mock.onPut(ANSWERS_URL).reply((config) => {
      const payload = JSON.parse(String(config.data)) as { version: number; answers: Array<{ questionId: string; optionIds: string[] }> }
      return [200, ok({ ...ATTEMPT, version: payload.version + 1, answers: payload.answers, answeredCount: 1 })]
    })
    const root = await startFromDescription()
    await choose('question-1', 'option-b')
    button('保存答案').click()
    await until(() => root.textContent?.includes('版本冲突') === true, () => root.textContent ?? '')
    expect(host?.querySelector<HTMLInputElement>('input[value="option-b"]')?.checked).toBe(true)
    expect(mock.history.put).toHaveLength(1)

    button('重新加载最新作答').click()
    await until(() => root.textContent?.includes('本地未保存答案已保留') === true, () => root.textContent ?? '')
    expect(host?.querySelector<HTMLInputElement>('input[value="option-b"]')?.checked).toBe(true)
    button('保存答案').click()
    await until(() => mock.history.put.length === 2, () => 'missing save after reload')
    expect(JSON.parse(String(mock.history.put[1]?.data))).toMatchObject({
      version: 0,
      answers: [
        { questionId: 'question-1', optionIds: ['option-b'] },
        { questionId: 'question-2', optionIds: [] },
      ],
    })
  })

  it('schedules a follow-up autosave when answers change during an in-flight save', async () => {
    mock.onGet(DESCRIPTION_URL).reply(200, ok(DESCRIPTION))
    mock.onPost(START_URL).reply(200, ok(ATTEMPT))
    let finishFirstSave!: (response: [number, ReturnType<typeof ok>]) => void
    mock.onPut(ANSWERS_URL).replyOnce(() => new Promise<[number, ReturnType<typeof ok>]>((resolve) => {
      finishFirstSave = resolve
    }))
    mock.onPut(ANSWERS_URL).reply((config) => {
      const payload = JSON.parse(String(config.data)) as { version: number; answers: Array<{ questionId: string; optionIds: string[] }> }
      return [200, ok({ ...ATTEMPT, version: payload.version + 1, answers: payload.answers, answeredCount: 2 })]
    })
    const root = await startFromDescription()
    await choose('question-1', 'option-b')
    button('保存答案').click()
    await until(() => mock.history.put.length === 1, () => 'missing first save')
    await choose('question-2', 'option-c')
    finishFirstSave([200, ok({ ...ATTEMPT, version: 1 })])
    await until(() => mock.history.put.length === 2, () => root.textContent ?? '')
    expect(JSON.parse(String(mock.history.put[1]?.data))).toEqual({
      version: 1,
      answers: [
        { questionId: 'question-1', optionIds: ['option-b'] },
        { questionId: 'question-2', optionIds: ['option-c'] },
      ],
    })
  })

  it('reuses the submit idempotency key on network failure and prevents concurrent submits', async () => {
    mock.onGet(DESCRIPTION_URL).reply(200, ok(DESCRIPTION))
    mock.onPost(START_URL).reply(200, ok(ATTEMPT))
    mock.onPut(ANSWERS_URL).reply(200, ok({
      ...ATTEMPT, version: 1, answers: [{ questionId: 'question-1', optionIds: ['option-b'] }, { questionId: 'question-2', optionIds: [] }], answeredCount: 1,
    }))
    mock.onPost(SUBMIT_URL).networkErrorOnce()
    mock.onPost(SUBMIT_URL).reply(200, ok(RESULT))
    const root = await startFromDescription()
    await choose('question-1', 'option-b')
    button('保存答案').click()
    await until(() => root.textContent?.includes('答案已保存') === true, () => root.textContent ?? '')
    await choose('question-2', 'option-c')
    button('交卷').click()
    button('交卷').click()
    await until(() => root.textContent?.includes('交卷失败') === true, () => root.textContent ?? '')
    expect(mock.history.post.filter((request) => request.url === SUBMIT_URL)).toHaveLength(1)
    button('交卷').click()
    await nextTick()
    button('确认交卷').click()
    await until(() => root.textContent?.includes('测验结果') === true, () => root.textContent ?? '')
    const submits = mock.history.post.filter((request) => request.url === SUBMIT_URL)
    expect(submits).toHaveLength(2)
    expect(headerOf(submits[0], 'Idempotency-Key')).toBe(headerOf(submits[1], 'Idempotency-Key'))
  })

  it('loads an existing result and starts a retake with a fresh key', async () => {
    mock.onGet(RESULT_URL).reply(200, ok(RESULT))
    mock.onPost(START_URL).reply(200, ok({ ...ATTEMPT, attemptId: 'attempt-2' }))
    const root = await mount(QuizAttemptView, `/quizzes/attempts/${ATTEMPT_ID}?courseId=${COURSE_ID}`)
    await until(() => root.textContent?.includes('测验结果') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('返回课程')
    button('重新作答').click()
    await until(() => root.querySelectorAll('input[type="radio"]').length === 2, () => root.textContent ?? '')
    expect(mock.history.post).toHaveLength(1)
    expect(router?.currentRoute.value.path).toBe('/quizzes/attempts/new')
  })

  it('keeps the result after a failed retake and retries with the same idempotency key', async () => {
    mock.onGet(RESULT_URL).reply(200, ok(RESULT))
    mock.onPost(START_URL).networkErrorOnce()
    mock.onPost(START_URL).reply(200, ok({ ...ATTEMPT, attemptId: 'attempt-2' }))
    const root = await mount(QuizAttemptView, `/quizzes/attempts/${ATTEMPT_ID}?courseId=${COURSE_ID}`)
    await until(() => root.textContent?.includes('测验结果') === true, () => root.textContent ?? '')

    button('重新作答').click()
    await until(() => root.textContent?.includes('重新作答失败') === true, () => root.textContent ?? '')
    expect(root.textContent).toContain('测验结果')
    expect(root.textContent).toContain('15')
    expect(root.querySelectorAll('input[type="radio"], input[type="checkbox"]')).toHaveLength(0)
    expect(router?.currentRoute.value.params.attemptId).toBe(ATTEMPT_ID)

    button('重试重新作答').click()
    await until(() => root.querySelectorAll('input[type="radio"]').length === 2, () => root.textContent ?? '')
    const starts = mock.history.post.filter((request) => request.url === START_URL)
    expect(starts).toHaveLength(2)
    expect(headerOf(starts[0], 'Idempotency-Key')).toBe(headerOf(starts[1], 'Idempotency-Key'))
    expect(router?.currentRoute.value.path).toBe('/quizzes/attempts/new')
  })

  it('offers recovery for an unsubmitted attempt and hides other learners records', async () => {
    mock.onGet(RESULT_URL).reply(409, failure('ATTEMPT_NOT_SUBMITTED'))
    mock.onPost(START_URL).reply(200, ok(ATTEMPT))
    const root = await mount(QuizAttemptView, `/quizzes/attempts/${ATTEMPT_ID}?courseId=${COURSE_ID}`)
    await until(() => root.textContent?.includes('恢复未交卷作答') === true, () => root.textContent ?? '')
    button('恢复作答').click()
    await until(() => root.querySelectorAll('input[type="radio"]').length === 2, () => root.textContent ?? '')

    app?.unmount()
    host?.remove()
    mock.resetHandlers()
    mock.onGet('/quiz-attempts/other').reply(404, failure('ATTEMPT_NOT_FOUND'))
    const hidden = await mount(QuizAttemptView, '/quizzes/attempts/other')
    await until(() => hidden.textContent?.includes('作答记录不存在或不属于当前账号') === true, () => hidden.textContent ?? '')
    expect(hidden.querySelector('input[type="radio"]')).toBeNull()
  })
})
